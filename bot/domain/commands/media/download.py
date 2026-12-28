import re
from pathlib import Path

from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import (
    ArgType,
    Category,
    CommandConfig,
    Flag,
    ParsedCommand,
    Platform,
)
from bot.domain.models.contents.media_source import held
from bot.domain.models.contents.message import BotMessage
from bot.domain.models.contents.video_content import VideoContent
from bot.domain.models.media.download_target import DownloadTarget
from bot.domain.services.media.media_downloader import MediaDownloader
from bot.domain.services.media.mp4 import Mp4


class DownloadCommand(Command):
    URL_REGEX = re.compile(r'https?://\S+')

    def __init__(self, downloader: MediaDownloader, *, spool: Path | None = None) -> None:
        super().__init__()
        # Where downloads land when the platform takes reply media from disk (#437, #462).
        self._spool = spool
        self._downloader = downloader

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='dl',
            aliases=['baixar'],
            flags=[Flag.SHOW, Flag.DM],
            args=ArgType.OPTIONAL,
            args_pattern=r'(?:https?://\S+[\s\S]*)?',
            args_label='url',
            category=Category.DOWNLOAD,
            platforms=[Platform.ALL],
            # A video rides base64 inside the reply JSON, held several times over.
            exclusive=True,
            status_keeps_chat=True,
        )

    @property
    def menu_description(self) -> str:
        return 'Baixe vídeos e fotos de qualquer URL (YouTube, Instagram, TikTok, etc.).'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        match = self.URL_REGEX.search(parsed.rest) or self.URL_REGEX.search(data.quoted_text or '')
        if not match:
            return [Reply.to(data).text('Cadê o link pra eu baixar? 🔗')]

        target = DownloadTarget.for_reply(self._spool, data.reply_media_max_bytes)
        media = await self._downloader.download(match.group(0), target=target)
        video = media.spooled or media.video
        if video is None:
            # One message per photo, in post order; the caption rides the first only.
            return [
                Reply.to(data).image(photo, media.title if index == 0 else None)
                for index, photo in enumerate(media.photos)
            ]
        # WhatsApp on Android rejects a video with no audio (X's GIFs), so it goes as a GIF.
        gif_playback = Mp4.is_silent(video)
        return [
            Reply.to(data).send(VideoContent(held(video), media.title, gif_playback=gif_playback))
        ]
