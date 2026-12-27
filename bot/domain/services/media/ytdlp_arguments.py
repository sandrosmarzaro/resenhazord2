from urllib.parse import urlparse

from bot.data.media.youtube_domains import YOUTUBE_DOMAINS
from bot.domain.models.media.download_target import DownloadTarget


def cookie_args(cookies_path: str) -> list[str]:
    return ['--cookies', cookies_path] if cookies_path else []


def max_filesize(max_bytes: int) -> str:
    return f'{max_bytes // DownloadTarget.MIB}M'


def section_args(seconds: int, max_bytes: int) -> list[str]:
    # ffmpeg downloads a cut, and yt-dlp skips --max-filesize for it: -fs caps it.
    return [
        '--download-sections',
        f'*0-{seconds}',
        '--downloader-args',
        f'ffmpeg:-fs {max_bytes}',
    ]


def is_youtube(url: str) -> bool:
    host = urlparse(url).hostname or ''
    return any(host == domain or host.endswith(f'.{domain}') for domain in YOUTUBE_DOMAINS)
