import random
from pathlib import Path
from typing import ClassVar

import anyio
import httpx
import structlog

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
from bot.domain.exceptions import DownloadError
from bot.domain.models.command_data import CommandData
from bot.domain.models.download_target import DownloadTarget
from bot.domain.models.message import BotMessage
from bot.domain.services.mp4 import Mp4
from bot.domain.services.youtube_shorts import YouTubeShorts
from bot.domain.services.ytdlp import YtDlpService

logger = structlog.get_logger()


class ShortCommand(Command):
    NO_RESULTS: ClassVar[str] = 'Não achei nenhum short sobre *{term}* 😕'
    DOWNLOAD_FAILED: ClassVar[str] = 'Não consegui baixar um short agora, tenta de novo! 😅'
    # YouTube refuses some shorts to a datacenter IP that plays the rest (#490), so a
    # failed one gives way to the next.
    MAX_DOWNLOAD_ATTEMPTS: ClassVar[int] = 3
    # All the attempts together hold the exclusive lane no longer than one ,dl download.
    DOWNLOAD_DEADLINE_SECONDS: ClassVar[float] = YtDlpService.DOWNLOAD_TIMEOUT_SECONDS

    def __init__(self, cookies_path: str = '', *, spool: Path | None = None) -> None:
        super().__init__()
        # Where downloads land when the platform takes reply media from disk (#437, #462).
        self._spool = spool
        self._cookies_path = cookies_path

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='short',
            flags=[Flag.SHOW, Flag.DM],
            args=ArgType.OPTIONAL,
            args_label='busca',
            category=Category.RANDOM,
            platforms=[Platform.ALL],
            # Same memory bound as ,dl: the video rides the reply as base64.
            exclusive=True,
            status_keeps_chat=True,
        )

    @property
    def menu_description(self) -> str:
        return 'Recebe um short aleatório do feed do YouTube, ou um sobre o que você buscar.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        try:
            return await self._send_random_short(data, parsed.rest.strip())
        except (RuntimeError, TimeoutError, httpx.HTTPError) as error:
            raise DownloadError(self.DOWNLOAD_FAILED, detail=str(error)) from error

    async def _send_random_short(self, data: CommandData, term: str) -> list[BotMessage]:
        shorts = await YouTubeShorts.search(term) if term else await YouTubeShorts.feed()
        if not shorts:
            return [Reply.to(data).text(self.NO_RESULTS.format(term=term))]
        with anyio.fail_after(self.DOWNLOAD_DEADLINE_SECONDS):
            video, caption = await self._download_first(
                random.sample(shorts, min(len(shorts), self.MAX_DOWNLOAD_ATTEMPTS)),
                DownloadTarget.for_reply(self._spool, data.reply_media_max_bytes),
            )
        return [Reply.to(data).video_buffer(video, caption, gif_playback=Mp4.is_silent(video))]

    async def _download_first(
        self, urls: list[str], target: DownloadTarget
    ) -> tuple[bytes | Path, str]:
        *spares, last = urls
        for url in spares:
            try:
                return await YtDlpService.download_merged(url, self._cookies_path, target=target)
            except RuntimeError:
                # Not the error: yt-dlp's stderr can carry a signed media URL.
                logger.warning('short_skipped', url=url)
        return await YtDlpService.download_merged(last, self._cookies_path, target=target)
