from urllib.parse import urlparse

from bot.domain.services.media.ytdlp_arguments import cookie_args
from bot.ports.outside.http_port import HttpPort
from bot.ports.outside.process_port import ProcessPort


class YtDlpPhoto:
    """The photo of a post that has no video."""

    MAX_BUFFER = 100 * 1024 * 1024
    HOST_SUFFIX = '.fbcdn.net'
    METADATA_TIMEOUT_SECONDS = 60

    def __init__(self, http: HttpPort, run_process: ProcessPort) -> None:
        self._http = http
        self._run_process = run_process

    async def download(self, url: str, cookies_path: str = '') -> tuple[bytes, str]:
        cookies = cookie_args(cookies_path)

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
        if image.scheme != 'https' or not (image.hostname or '').endswith(self.HOST_SUFFIX):
            msg = f'Unexpected image host: {image.hostname}'
            raise RuntimeError(msg)

        image_buffer = await self._http.get_buffer(image_url)
        if len(image_buffer) > self.MAX_BUFFER:
            msg = 'Image exceeds maximum buffer size'
            raise RuntimeError(msg)

        return image_buffer, title
