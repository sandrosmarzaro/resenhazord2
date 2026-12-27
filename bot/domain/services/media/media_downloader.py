from pathlib import Path

from bot.data.media.download_errors import (
    FALLBACK_MESSAGE,
    NO_VIDEO_IN_POST,
    NO_VIDEO_IN_TWEET,
    YTDLP_ERROR_MESSAGES,
)
from bot.domain.exceptions import DownloadError
from bot.domain.models.media.download_target import DownloadTarget
from bot.domain.models.media.downloaded_media import DownloadedMedia
from bot.domain.services.media.x_photos import XPhotoService
from bot.domain.services.media.ytdlp import YtDlpService
from bot.domain.services.media.ytdlp_photo import YtDlpPhoto


class MediaDownloader:
    """A link's media through yt-dlp, photo posts included, failing with the user's reply."""

    def __init__(
        self,
        x_photo_service: XPhotoService,
        yt_dlp_service: YtDlpService,
        yt_dlp_photo: YtDlpPhoto,
        cookies_path: str = '',
    ) -> None:
        self._x_photo_service = x_photo_service
        self._yt_dlp_service = yt_dlp_service
        self._yt_dlp_photo = yt_dlp_photo
        self._cookies_path = cookies_path

    async def download(
        self, url: str, seconds: int | None = None, *, target: DownloadTarget | None = None
    ) -> DownloadedMedia:
        try:
            return await self._fetch(url, seconds, target)
        except DownloadError:
            # The target raises it for a file over the cap, with its own message.
            raise
        except RuntimeError as error:
            raise DownloadError(self._match_error(str(error)), detail=str(error)) from error
        except Exception as error:
            raise DownloadError(FALLBACK_MESSAGE, detail=str(error)) from error

    async def _fetch(
        self, url: str, seconds: int | None, target: DownloadTarget | None
    ) -> DownloadedMedia:
        try:
            video, title = await self._yt_dlp_service.download(
                url, self._cookies_path, seconds, target=target
            )
        except RuntimeError as error:
            return await self._fetch_photos(url, error)
        if isinstance(video, Path):
            return DownloadedMedia(title, spooled=video)
        return DownloadedMedia(title, video=video)

    async def _fetch_photos(self, url: str, error: RuntimeError) -> DownloadedMedia:
        if NO_VIDEO_IN_POST in str(error):
            image, title = await self._yt_dlp_photo.download(url, self._cookies_path)
            return DownloadedMedia(title, photos=(image,))
        if NO_VIDEO_IN_TWEET not in str(error):
            raise error
        photos, title = await self._x_photo_service.download(str(error))
        if not photos:
            raise error
        return DownloadedMedia(title, photos=tuple(photos))

    @staticmethod
    def _match_error(error: str) -> str:
        for pattern, message in YTDLP_ERROR_MESSAGES.items():
            if pattern in error:
                return message
        return FALLBACK_MESSAGE
