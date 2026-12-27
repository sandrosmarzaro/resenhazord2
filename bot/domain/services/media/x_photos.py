import re
from typing import ClassVar
from urllib.parse import urlparse

import httpx
import structlog

from bot.data.media.download_errors import NO_VIDEO_IN_TWEET
from bot.domain.services.media.ytdlp_photo import YtDlpPhoto
from bot.ports.outside.http_port import HttpPort

logger = structlog.get_logger()


class XPhotoService:
    """yt-dlp's X extractor exposes no photos, so photo tweets go through the FxTwitter API."""

    API_URL: ClassVar[str] = 'https://api.fxtwitter.com/status/{status_id}'
    PHOTO_HOST: ClassVar[str] = 'pbs.twimg.com'
    # yt-dlp names the status id in its error whatever the link was (x.com, t.co, ...).
    STATUS_IN_ERROR: ClassVar[re.Pattern[str]] = re.compile(
        rf'\[twitter\] (\d+): {re.escape(NO_VIDEO_IN_TWEET)}'
    )
    # FxTwitter answers 403 to httpx's default python-httpx User-Agent.
    USER_AGENT: ClassVar[str] = 'resenhazord2-bot (+https://github.com/sandrosmarzaro/resenhazord2)'

    def __init__(self, http: HttpPort) -> None:
        self._http = http

    async def download(self, ytdlp_error: str) -> tuple[list[bytes], str]:
        tweet = await self._tweet(ytdlp_error)
        photo_urls = [
            photo.get('url', '')
            for photo in (tweet.get('media') or {}).get('photos', [])
            if self._is_x_photo(photo.get('url', ''))
        ]
        photos = [await self._fetch(photo_url) for photo_url in photo_urls]
        title = f'{(tweet.get("author") or {}).get("name", "")} - {tweet.get("text", "")}'
        return photos, title

    async def _tweet(self, ytdlp_error: str) -> dict:
        match = self.STATUS_IN_ERROR.search(ytdlp_error)
        if not match:
            return {}
        try:
            response = await self._http.get(
                self.API_URL.format(status_id=match.group(1)),
                headers={'User-Agent': self.USER_AGENT},
            )
            response.raise_for_status()
            body = response.json()
        except (httpx.HTTPError, ValueError) as error:
            # A third-party API: when it is down the user still gets the no-video reply.
            logger.warning('upstream_failed', upstream='fxtwitter', error=str(error))
            return {}
        return body.get('tweet') or {}

    @classmethod
    def _is_x_photo(cls, photo_url: str) -> bool:
        photo = urlparse(photo_url)
        return photo.scheme == 'https' and photo.hostname == cls.PHOTO_HOST

    async def _fetch(self, photo_url: str) -> bytes:
        photo = await self._http.get_buffer(photo_url)
        if len(photo) > YtDlpPhoto.MAX_BUFFER:
            msg = 'Image exceeds maximum buffer size'
            raise RuntimeError(msg)
        return photo
