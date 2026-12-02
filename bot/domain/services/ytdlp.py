import asyncio
import tempfile
from pathlib import Path
from typing import ClassVar
from urllib.parse import urlparse

import anyio

from bot.data.youtube_domains import YOUTUBE_DOMAINS
from bot.infrastructure.http_client import HttpClient


class YtDlpService:
    MAX_BUFFER = 100 * 1024 * 1024  # 100 MB
    MIB: ClassVar[int] = 1024 * 1024
    # Under the 24 MiB reply ceiling once base64-encoded (ReplyCeiling, #437), so yt-dlp
    # picks a format the gateway can take instead of one the core refuses to send.
    INLINE_MAX_BYTES: ClassVar[int] = 16 * MIB
    # WhatsApp's video limit, once reply media goes by reference and skips that ceiling.
    REFERENCE_MAX_BYTES: ClassVar[int] = 100 * MIB
    # H.264 and AAC, which every WhatsApp client plays.
    MERGED_FORMAT = 'bv*[vcodec^=avc1]+ba[ext=m4a]/b[ext=mp4]'
    CAPTION_TEMPLATE = '%(title)s · %(channel)s'
    # Signed-in YouTube needs its player's n challenge solved; the image ships Node.
    JS_RUNTIME = 'node'
    IMAGE_HOST_SUFFIX = '.fbcdn.net'

    @classmethod
    def max_bytes(cls, *, by_reference: bool) -> int:
        # Only a reply that goes out by reference skips the inline ceiling.
        return cls.REFERENCE_MAX_BYTES if by_reference else cls.INLINE_MAX_BYTES

    @classmethod
    def _max_filesize(cls, max_bytes: int) -> str:
        return f'{max_bytes // cls.MIB}M'

    @classmethod
    async def download(
        cls,
        url: str,
        cookies_path: str = '',
        seconds: int | None = None,
        *,
        max_bytes: int | None = None,
    ) -> tuple[bytes, str]:
        cap = max_bytes or cls.INLINE_MAX_BYTES
        # A clip of the first seconds is cut by ffmpeg into the merge's mp4.
        if seconds:
            return await cls.download_merged(url, cookies_path, seconds, max_bytes=cap)
        cookies = cls._cookie_args(cookies_path)

        title_proc = await asyncio.create_subprocess_exec(
            'yt-dlp',
            *cookies,
            '--playlist-items',
            '1',
            '--print',
            'title',
            url,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        title_stdout, _ = await title_proc.communicate()
        title = title_stdout.decode().strip() or 'Vídeo'
        if cls._is_youtube(url):
            video, _ = await cls.download_merged(url, cookies_path, max_bytes=cap)
            return video, title

        with tempfile.TemporaryDirectory() as directory:
            video = Path(directory) / 'video'
            await cls._run_to_file(
                [
                    *cookies,
                    '--playlist-items',
                    '1',
                    '-f',
                    'best[ext=mp4]/best',
                    # The best format under the cap; --max-filesize alone aborts on the top one.
                    '-S',
                    f'size:{cls._max_filesize(cap)}',
                    '--max-filesize',
                    cls._max_filesize(cap),
                    '-o',
                    str(video),
                    url,
                ],
                video,
                cap,
            )
            return video.read_bytes(), title

    @classmethod
    async def download_merged(
        cls,
        url: str,
        cookies_path: str = '',
        seconds: int | None = None,
        *,
        max_bytes: int | None = None,
    ) -> tuple[bytes, str]:
        # YouTube no longer serves one mp4 with both streams, so they merge into one.
        cap = max_bytes or cls.INLINE_MAX_BYTES
        cookies = cls._cookie_args(cookies_path)
        sections = cls._section_args(seconds, cap) if seconds else []
        with tempfile.TemporaryDirectory() as directory:
            video = Path(directory) / 'video.mp4'
            caption = await cls._run_to_file(
                [
                    *cookies,
                    '--js-runtimes',
                    cls.JS_RUNTIME,
                    # The caption rides the same run; --print alone would skip the download.
                    '--no-simulate',
                    '--print',
                    cls.CAPTION_TEMPLATE,
                    '--playlist-items',
                    '1',
                    '-f',
                    cls.MERGED_FORMAT,
                    '-S',
                    f'size:{cls._max_filesize(cap)}',
                    '--max-filesize',
                    cls._max_filesize(cap),
                    *sections,
                    '--merge-output-format',
                    'mp4',
                    '-o',
                    str(Path(directory) / 'video.%(ext)s'),
                    url,
                ],
                video,
                cap,
            )
            return video.read_bytes(), caption

    @staticmethod
    async def _run_to_file(arguments: list[str], file: Path, max_bytes: int) -> str:
        process = await asyncio.create_subprocess_exec(
            'yt-dlp',
            *arguments,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await process.communicate()
        video = anyio.Path(file)
        # An over-cap file aborts with exit 0 and writes nothing.
        if process.returncode != 0 or not await video.exists():
            msg = f'yt-dlp failed: {stderr.decode().strip()}'
            raise RuntimeError(msg)
        # A cut overshoots -fs a little, a merge's streams are capped one by one, and a
        # stream of unknown size slips past --max-filesize.
        if (await video.stat()).st_size > max_bytes:
            await video.unlink()
            msg = 'File is larger than max-filesize'
            raise RuntimeError(msg)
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

    @classmethod
    async def download_image(cls, url: str, cookies_path: str = '') -> tuple[bytes, str]:
        cookies = cls._cookie_args(cookies_path)

        # Photo posts have no formats; the full-size photo is the best thumbnail.
        proc = await asyncio.create_subprocess_exec(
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
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()

        if proc.returncode != 0:
            msg = f'yt-dlp failed: {stderr.decode().strip()}'
            raise RuntimeError(msg)

        title, *_, image_url = stdout.decode().splitlines()
        image = urlparse(image_url)
        if image.scheme != 'https' or not (image.hostname or '').endswith(cls.IMAGE_HOST_SUFFIX):
            msg = f'Unexpected image host: {image.hostname}'
            raise RuntimeError(msg)

        image_buffer = await HttpClient.get_buffer(image_url)
        if len(image_buffer) > cls.MAX_BUFFER:
            msg = 'Image exceeds maximum buffer size'
            raise RuntimeError(msg)

        return image_buffer, title
