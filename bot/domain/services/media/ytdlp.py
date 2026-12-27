import contextlib
from pathlib import Path

import anyio

from bot.domain.models.media.download_target import DownloadTarget
from bot.domain.services.media.ytdlp_arguments import (
    cookie_args,
    is_youtube,
    max_filesize,
    section_args,
)
from bot.ports.outside.process_port import ProcessPort


class YtDlpService:
    # H.264 and AAC, which every WhatsApp client plays.
    MERGED_FORMAT = 'bv*[vcodec^=avc1]+ba[ext=m4a]/b[ext=mp4]'
    CAPTION_TEMPLATE = '%(title)s · %(channel)s'
    # Signed-in YouTube needs its player's n challenge solved; the image ships Node.
    JS_RUNTIME = 'node'
    METADATA_TIMEOUT_SECONDS = 60
    # A 100 MiB download and its merge on the core node.
    DOWNLOAD_TIMEOUT_SECONDS = 600

    def __init__(self, run_process: ProcessPort) -> None:
        self._run_process = run_process

    async def download(
        self,
        url: str,
        cookies_path: str = '',
        seconds: int | None = None,
        *,
        target: DownloadTarget | None = None,
    ) -> tuple[bytes | Path, str]:
        target = target or DownloadTarget.for_reply()
        # A clip of the first seconds is cut by ffmpeg into the merge's mp4.
        if seconds:
            return await self.download_merged(url, cookies_path, seconds, target=target)
        cookies = cookie_args(cookies_path)

        title_stdout = b''
        # A photo post fails here too, and its photos come after the video run fails.
        with contextlib.suppress(RuntimeError):
            title_stdout, _ = await self._run_process(
                'yt-dlp',
                *cookies,
                '--playlist-items',
                '1',
                '--print',
                'title',
                url,
                timeout_seconds=self.METADATA_TIMEOUT_SECONDS,
                error=RuntimeError,
            )
        title = title_stdout.decode().strip() or 'Vídeo'
        if is_youtube(url):
            video, _ = await self.download_merged(url, cookies_path, target=target)
            return video, title

        with target.file() as video:
            await self._run_to_file(
                [
                    *cookies,
                    '--playlist-items',
                    '1',
                    '-f',
                    'best[ext=mp4]/best',
                    # The best format under the cap; --max-filesize alone aborts on the top one.
                    '-S',
                    f'size:{max_filesize(target.max_bytes)}',
                    '--max-filesize',
                    max_filesize(target.max_bytes),
                    '-o',
                    str(video),
                    url,
                ],
                video,
            )
            return target.keep(video), title

    async def download_merged(
        self,
        url: str,
        cookies_path: str = '',
        seconds: int | None = None,
        *,
        target: DownloadTarget | None = None,
    ) -> tuple[bytes | Path, str]:
        # YouTube no longer serves one mp4 with both streams, so they merge into one.
        target = target or DownloadTarget.for_reply()
        cookies = cookie_args(cookies_path)
        sections = section_args(seconds, target.max_bytes) if seconds else []
        with target.file() as name:
            video = name.with_suffix('.mp4')
            caption = await self._run_to_file(
                [
                    *cookies,
                    '--js-runtimes',
                    self.JS_RUNTIME,
                    # The caption rides the same run; --print alone would skip the download.
                    '--no-simulate',
                    '--print',
                    self.CAPTION_TEMPLATE,
                    '--playlist-items',
                    '1',
                    '-f',
                    self.MERGED_FORMAT,
                    '-S',
                    f'size:{max_filesize(target.max_bytes)}',
                    '--max-filesize',
                    max_filesize(target.max_bytes),
                    *sections,
                    '--merge-output-format',
                    'mp4',
                    '-o',
                    f'{name}.%(ext)s',
                    url,
                ],
                video,
            )
            return target.keep(video), caption

    async def _run_to_file(self, arguments: list[str], file: Path) -> str:
        stdout, stderr = await self._run_process(
            'yt-dlp',
            *arguments,
            timeout_seconds=self.DOWNLOAD_TIMEOUT_SECONDS,
            error=RuntimeError,
        )
        video = anyio.Path(file)
        # An over-cap file ends with exit 0 and nothing written.
        size = (await video.stat()).st_size if await video.exists() else 0
        if not size:
            msg = f'yt-dlp failed: {stderr.decode().strip()}'
            raise RuntimeError(msg)
        return stdout.decode().strip()
