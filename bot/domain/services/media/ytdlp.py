import contextlib
from pathlib import Path
from urllib.parse import urlparse

import anyio

from bot.data.media.youtube_domains import YOUTUBE_DOMAINS
from bot.domain.models.media.download_target import DownloadTarget
from bot.ports.outside.http_port import HttpPort
from bot.ports.outside.process_port import ProcessPort


class YtDlpService:
    MAX_BUFFER = 100 * 1024 * 1024  # 100 MB
    # H.264 and AAC, which every WhatsApp client plays.
    MERGED_FORMAT = 'bv*[vcodec^=avc1]+ba[ext=m4a]/b[ext=mp4]'
    CAPTION_TEMPLATE = '%(title)s · %(channel)s'
    # Signed-in YouTube needs its player's n challenge solved; the image ships Node.
    JS_RUNTIME = 'node'
    IMAGE_HOST_SUFFIX = '.fbcdn.net'
    METADATA_TIMEOUT_SECONDS = 60
    # A 100 MiB download and its merge on the core node.
    DOWNLOAD_TIMEOUT_SECONDS = 600

    def __init__(self, http: HttpPort, run_process: ProcessPort) -> None:
        self._http = http
        self._run_process = run_process

    @staticmethod
    def _max_filesize(max_bytes: int) -> str:
        return f'{max_bytes // DownloadTarget.MIB}M'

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
        cookies = self._cookie_args(cookies_path)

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
        if self._is_youtube(url):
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
                    f'size:{self._max_filesize(target.max_bytes)}',
                    '--max-filesize',
                    self._max_filesize(target.max_bytes),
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
        cookies = self._cookie_args(cookies_path)
        sections = self._section_args(seconds, target.max_bytes) if seconds else []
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
                    f'size:{self._max_filesize(target.max_bytes)}',
                    '--max-filesize',
                    self._max_filesize(target.max_bytes),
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
        # An over-cap file aborts with exit 0 and writes nothing.
        size = (await video.stat()).st_size if await video.exists() else 0
        if not size:
            msg = f'yt-dlp failed: {stderr.decode().strip()}'
            raise RuntimeError(msg)
        # A cut overshoots -fs a little, a merge's streams are capped one by one, and a
        # stream of unknown size slips past --max-filesize, so DownloadTarget.keep checks it.
        return stdout.decode().strip()

    @classmethod
    def _section_args(cls, seconds: int, max_bytes: int) -> list[str]:
        # ffmpeg downloads a cut, and yt-dlp skips --max-filesize for it: -fs caps it.
        return [
            '--download-sections',
            f'*0-{seconds}',
            '--downloader-args',
            f'ffmpeg:-fs {max_bytes}',
        ]

    @staticmethod
    def _cookie_args(cookies_path: str) -> list[str]:
        return ['--cookies', cookies_path] if cookies_path else []

    @staticmethod
    def _is_youtube(url: str) -> bool:
        host = urlparse(url).hostname or ''
        return any(host == domain or host.endswith(f'.{domain}') for domain in YOUTUBE_DOMAINS)

    async def download_image(self, url: str, cookies_path: str = '') -> tuple[bytes, str]:
        cookies = self._cookie_args(cookies_path)

        # Photo posts have no formats; the full-size photo is the best thumbnail.
        stdout, _ = await self._run_process(
            'yt-dlp',
            *cookies,
            '--ignore-no-formats-error',
            '--playlist-items',
            '1',
            '--print',
            'title',
            '--print',
            'thumbnail',
            url,
            timeout_seconds=self.METADATA_TIMEOUT_SECONDS,
            error=RuntimeError,
        )
        title, *_, image_url = stdout.decode().splitlines()
        image = urlparse(image_url)
        if image.scheme != 'https' or not (image.hostname or '').endswith(self.IMAGE_HOST_SUFFIX):
            msg = f'Unexpected image host: {image.hostname}'
            raise RuntimeError(msg)

        image_buffer = await self._http.get_buffer(image_url)
        if len(image_buffer) > self.MAX_BUFFER:
            msg = 'Image exceeds maximum buffer size'
            raise RuntimeError(msg)

        return image_buffer, title
