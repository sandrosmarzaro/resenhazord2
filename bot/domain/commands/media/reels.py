import random
from pathlib import Path
from typing import ClassVar

import httpx

from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.exceptions import DownloadError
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
from bot.domain.services.media.instagram_reels import InstagramReels
from bot.domain.services.media.mp4 import Mp4
from bot.domain.services.media.ytdlp import YtDlpService


class ReelsCommand(Command):
    DOWNLOAD_FAILED: ClassVar[str] = 'Não consegui baixar um reels agora, tenta de novo! 😅'

    def __init__(
        self,
        instagram_reels: InstagramReels,
        yt_dlp_service: YtDlpService,
        cookies_path: str = '',
        *,
        spool: Path | None = None,
    ) -> None:
        super().__init__()
        self._instagram_reels = instagram_reels
        self._yt_dlp_service = yt_dlp_service
        # Where downloads land when the platform takes reply media from disk (#437, #462).
        self._spool = spool
        self._cookies_path = cookies_path

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='reels',
            flags=[Flag.SHOW, Flag.DM],
            args=ArgType.NONE,
            category=Category.RANDOM,
            platforms=[Platform.ALL],
            # Same memory bound as ,dl: the video rides the reply as base64.
            exclusive=True,
            status_keeps_chat=True,
        )

    @property
    def menu_description(self) -> str:
        return 'Recebe um reels aleatório do feed do Instagram.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        try:
            return await self._send_random_reel(data)
        except (RuntimeError, httpx.HTTPError) as error:
            raise DownloadError(self.DOWNLOAD_FAILED, detail=str(error)) from error

    async def _send_random_reel(self, data: CommandData) -> list[BotMessage]:
        reels = await self._instagram_reels.feed()
        # Instagram serves reels as one mp4 with both streams, the same path ,dl takes.
        video, title = await self._yt_dlp_service.download(
            random.choice(reels),
            self._cookies_path,
            target=DownloadTarget.for_reply(self._spool, data.reply_media_max_bytes),
        )
        return [
            Reply.to(data).send(VideoContent(held(video), title, gif_playback=Mp4.is_silent(video)))
        ]
