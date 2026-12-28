import random
from pathlib import Path
from typing import ClassVar

import anyio
import httpx
import structlog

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
from bot.domain.services.media.mp4 import Mp4
from bot.domain.services.media.youtube_shorts import YouTubeShorts
from bot.domain.services.media.ytdlp import YtDlpService

logger = structlog.get_logger()


class ShortCommand(Command):
    NO_RESULTS: ClassVar[str] = 'Não achei nenhum short sobre *{term}* 😕'
    DOWNLOAD_FAILED: ClassVar[str] = 'Não consegui baixar um short agora, tenta de novo! 😅'
    LINK: ClassVar[str] = 'Não consegui baixar esse short, mas dá pra ver por aqui 👇\n{url}'
    # YouTube refuses some shorts to a datacenter IP that plays the rest (#490).
    MAX_DOWNLOAD_ATTEMPTS: ClassVar[int] = 3
    # All the attempts together hold the exclusive lane no longer than one ,dl download.
    DOWNLOAD_DEADLINE_SECONDS: ClassVar[float] = YtDlpService.DOWNLOAD_TIMEOUT_SECONDS

    def __init__(
        self,
        you_tube_shorts: YouTubeShorts,
        yt_dlp_service: YtDlpService,
        cookies_path: str = '',
        *,
        spool: Path | None = None,
    ) -> None:
        super().__init__()
        self._you_tube_shorts = you_tube_shorts
        self._yt_dlp_service = yt_dlp_service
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
        except (RuntimeError, httpx.HTTPError) as error:
            raise DownloadError(self.DOWNLOAD_FAILED, detail=str(error)) from error

    async def _send_random_short(self, data: CommandData, term: str) -> list[BotMessage]:
        shorts = (
            await self._you_tube_shorts.search(term) if term else await self._you_tube_shorts.feed()
        )
        if not shorts:
            return [Reply.to(data).text(self.NO_RESULTS.format(term=term))]
        urls = random.sample(shorts, min(len(shorts), self.MAX_DOWNLOAD_ATTEMPTS))
        target = DownloadTarget.for_reply(self._spool, data.reply_media_max_bytes)
        with anyio.move_on_after(self.DOWNLOAD_DEADLINE_SECONDS):
            for url in urls:
                try:
                    video, caption = await self._yt_dlp_service.download_merged(
                        url, self._cookies_path, target=target
                    )
                except RuntimeError:
                    # Not the error: yt-dlp's stderr can carry a signed media URL.
                    logger.warning('short_skipped', url=url)
                    continue
                silent = Mp4.is_silent(video)
                return [
                    Reply.to(data).send(VideoContent(held(video), caption, gif_playback=silent))
                ]
        return [Reply.to(data).text(self.LINK.format(url=urls[0]))]
