import re

from bot.domain.builders.reply import Reply
from bot.domain.commands.base import (
    ArgType,
    Category,
    Command,
    CommandConfig,
    Flag,
    ParsedCommand,
    Platform,
)
from bot.domain.models.command_data import CommandData
from bot.domain.models.message import BotMessage
from bot.domain.services.media_downloader import MediaDownloader
from bot.domain.services.mp4 import Mp4
from bot.domain.services.ytdlp import YtDlpService


class DownloadCommand(Command):
    URL_REGEX = re.compile(r'https?://\S+')

    def __init__(self, cookies_path: str = '', *, by_reference: bool = False) -> None:
        super().__init__()
        # Set when WhatsApp replies carry media by reference (#437), lifting the size cap.
        self._by_reference = by_reference
        self._downloader = MediaDownloader(cookies_path)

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
        )

    @property
    def menu_description(self) -> str:
        return 'Baixe vídeos e fotos de qualquer URL (YouTube, Instagram, TikTok, etc.).'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        match = self.URL_REGEX.search(parsed.rest) or self.URL_REGEX.search(data.quoted_text or '')
        if not match:
            return [Reply.to(data).text('Cadê o link pra eu baixar? 🔗')]

        cap = YtDlpService.max_bytes(by_reference=self._sends_by_reference(data))
        media = await self._downloader.download(match.group(0), max_bytes=cap)
        if media.video is None:
            # One message per photo, in post order; the caption rides the first only.
            return [
                Reply.to(data).image_buffer(photo, media.title if index == 0 else None)
                for index, photo in enumerate(media.photos)
            ]
        # X GIFs are audio-less MP4s, which WhatsApp on Android rejects as a plain
        # video ("something is wrong with the video file"); send them as GIFs.
        gif_playback = Mp4.is_silent(media.video)
        return [Reply.to(data).video_buffer(media.video, media.title, gif_playback=gif_playback)]

    def _sends_by_reference(self, data: CommandData) -> bool:
        # Discord and Telegram send media inline, so they keep the inline cap.
        return self._by_reference and data.platform == Platform.WHATSAPP
