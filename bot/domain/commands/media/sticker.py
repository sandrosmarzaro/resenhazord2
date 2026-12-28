import re
from typing import ClassVar

import structlog

from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.exceptions import StickerAudioError
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import (
    ArgType,
    Category,
    CommandConfig,
    OptionDef,
    ParsedCommand,
)
from bot.domain.models.contents.message import BotMessage
from bot.domain.models.contents.sticker_content import StickerContent
from bot.domain.services.media.media_downloader import MediaDownloader
from bot.domain.services.sticker.media_format import MediaFormat
from bot.domain.services.sticker.sticker_audio import StickerAudio
from bot.domain.services.sticker.sticker_creator import StickerCreator
from bot.domain.services.sticker.video_sticker_encoder import VideoStickerEncoder

logger = structlog.get_logger()


class StickerCommand(Command):
    MEDIA_TYPES = frozenset(('image', 'video', 'sticker'))
    STICKER_TYPES: ClassVar[list[str]] = ['crop', 'full', 'circle', 'rounded']
    MAX_SECONDS: ClassVar[int] = VideoStickerEncoder.MAX_VIDEO_DURATION
    # 1s up to the cap, spelled out so 0s, 11s or 7.5s stay part of the pack name.
    DURATION_PATTERN: ClassVar[str] = f'(?:{"|".join(map(str, range(MAX_SECONDS, 0, -1)))})s'
    MUTE = 'mute'
    LINK: ClassVar[re.Pattern[str]] = re.compile(r'https?://[^\s|]+')
    # The link, and the pipe that may follow it before pack | autor.
    LINK_ARG: ClassVar[re.Pattern[str]] = re.compile(r'https?://[^\s|]+\s*\|?')

    def __init__(
        self, sticker_audio: StickerAudio, creator: StickerCreator, downloader: MediaDownloader
    ) -> None:
        super().__init__()
        self._sticker_audio = sticker_audio
        self._downloader = downloader
        self._creator = creator

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='stic',
            aliases=['fig', 'figurinha', 'sticker'],
            options=[
                OptionDef(name='type', values=self.STICKER_TYPES),
                OptionDef(name='quality', pattern=r'-?\d{1,2}%?'),
                OptionDef(name='duration', pattern=self.DURATION_PATTERN),
            ],
            flags=[self.MUTE],
            args=ArgType.OPTIONAL,
            args_label='link | pack | autor',
            category=Category.DOWNLOAD,
        )

    @property
    def menu_description(self) -> str:
        return (
            'Transforme sua imagem anexada ou o vídeo de um link em sticker.'
            ' Vídeo vira sticker com áudio, use mute pra vir sem som e 5s pra usar só'
            f' os primeiros 5 segundos (até {self.MAX_SECONDS}s).'
        )

    def is_exclusive(self, data: CommandData) -> bool:
        # A link's video is a download as heavy as ,dl's; attached media runs alongside.
        return self._link(data, self.parser.parse(data.text)) is not None

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        link = self._link(data, parsed)
        if not self._has_sticker_media(data) and link is None:
            return [
                Reply.to(data).text(
                    'Burro burro! Você precisa enviar uma imagem, gif, sticker ou link'
                    ' para fazer um sticker! 🤦\u200d♂️'
                )
            ]

        sticker_type = parsed.options.get('type', 'full')
        quality_reduction = self._parse_quality_reduction(parsed.options.get('quality'))
        seconds = parsed.number('duration') or self.MAX_SECONDS
        pack, author = self._parse_pack_author(self.LINK_ARG.sub('', parsed.rest))
        pack = pack or StickerCreator.DEFAULT_PACK
        author = author or StickerCreator.DEFAULT_AUTHOR

        logger.debug(
            'sticker_command',
            jid=data.jid,
            media_type=data.media_type,
            sticker_type=sticker_type,
            quality_reduction=quality_reduction,
            seconds=seconds,
            pack=pack,
            author=author,
        )

        buffer = await self._source(data, link, seconds)
        sticker = await self._creator.create(buffer, sticker_type, quality_reduction, seconds)
        audio = None if self.MUTE in parsed.flags else await self._audio(data, buffer, seconds)
        return [Reply.to(data).send(StickerContent(sticker, pack, author, audio))]

    def _has_sticker_media(self, data: CommandData) -> bool:
        return data.has_media and data.media_type in self.MEDIA_TYPES

    def _link(self, data: CommandData, parsed: ParsedCommand) -> str | None:
        # Attached or quoted media wins over a link.
        if self._has_sticker_media(data):
            return None
        match = self.LINK.search(parsed.rest) or self.LINK.search(data.quoted_text or '')
        return match.group(0) if match else None

    async def _source(self, data: CommandData, link: str | None, seconds: int) -> bytes:
        if link is None:
            return await self._get_media(data)
        # A sticker plays at most its first seconds, so only those are downloaded.
        media = await self._downloader.download(link, seconds)
        return media.video or media.photos[0]

    async def _audio(self, data: CommandData, buffer: bytes, seconds: int) -> bytes | None:
        # A quoted audio sticker brings its audio along; a video brings its soundtrack.
        if data.media_audio:
            return data.media_audio
        if not MediaFormat.is_video(buffer):
            return None
        try:
            return await self._sticker_audio.from_video(buffer, seconds)
        except StickerAudioError:
            # The sticker is still worth sending without its sound.
            logger.warning('sticker_audio_failed', jid=data.jid, exc_info=True)
            return None

    @staticmethod
    def _parse_quality_reduction(token: str | None) -> int:
        if not token:
            return 0
        token = token.strip().removeprefix('-').rstrip('%')
        return int(token)

    @staticmethod
    def _parse_pack_author(args: str) -> tuple[str, str]:
        if not args:
            return '', ''
        if '|' in args:
            parts = args.split('|', maxsplit=1)
            return parts[0].strip(), parts[1].strip()
        return args.strip(), ''
