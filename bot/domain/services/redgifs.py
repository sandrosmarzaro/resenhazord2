import random
from http import HTTPStatus
from pathlib import Path
from typing import Any

import httpx

from bot.data.download_errors import FILE_TOO_LARGE_MESSAGE
from bot.data.redgifs_media import RedGifsMedia
from bot.domain.exceptions import DownloadError, ExternalServiceError, MediaNotFoundError
from bot.domain.models.download_target import DownloadTarget
from bot.domain.services.minors_filter import MinorsFilter
from bot.domain.services.mp4_remux import Mp4Remux
from bot.infrastructure.http_client import HttpClient, ResponseTooLargeError


class RedGifs:
    """Draws one trending item for a tag, with a temporary token that needs no account.

    It drops items whose tags or niches point to minors. That is a denylist over tags people
    write, so it reduces the risk and can't rule it out."""

    API_URL = 'https://api.redgifs.com/v2'
    REQUEST_TIMEOUT_SECONDS = 30.0
    PAGE_SIZE = 40
    # Deeper trending pages drift away from the tag.
    MAX_PAGE = 10
    VIDEO_TYPE = 1
    VIDEOS_ONLY = 'g'
    DOWNLOAD_SUFFIX = '.download'
    VIDEO_SUFFIX = '.mp4'

    def __init__(self) -> None:
        self._token: str | None = None

    async def random_media(self, tag: str, *, video_only: bool = False) -> RedGifsMedia:
        params: dict[str, Any] = {'tags': tag, 'order': 'trending', 'count': self.PAGE_SIZE}
        if video_only:
            params['type'] = self.VIDEOS_ONLY
        items = await self._random_page(params)
        safe = [item for item in items if not self._points_to_minors(item)]
        if not safe:
            msg = 'Não achei nada nessa categoria agora, tenta de novo'
            raise ExternalServiceError(msg)
        item = random.choice(safe)
        return RedGifsMedia(url=item['urls']['sd'], is_video=item['type'] == self.VIDEO_TYPE)

    @classmethod
    async def download(cls, video_url: str, target: DownloadTarget | None = None) -> bytes | Path:
        # WhatsApp rejects RedGifs' mp4 as is, so it goes remuxed, not as a URL. Both
        # files stay on disk: by reference, only the remuxed one's path comes back.
        target = target or DownloadTarget.for_reply()
        with target.file() as name:
            source = name.with_suffix(cls.DOWNLOAD_SUFFIX)
            video = name.with_suffix(cls.VIDEO_SUFFIX)
            await cls._fetch(video_url, source, target.max_bytes)
            try:
                await Mp4Remux.remux(source, video)
            finally:
                source.unlink()
            return target.keep(video)

    @classmethod
    async def _fetch(cls, video_url: str, file: Path, max_bytes: int) -> None:
        try:
            await HttpClient.download(
                video_url, file, max_bytes, timeout=cls.REQUEST_TIMEOUT_SECONDS
            )
        except ResponseTooLargeError as error:
            raise DownloadError(FILE_TOO_LARGE_MESSAGE, detail=str(error)) from error

    async def _random_page(self, params: dict[str, Any]) -> list[dict[str, Any]]:
        # A page past the tag's last one is a 500, so the first page says how many there are.
        first = await self._search({**params, 'page': 1})
        pages = min(first['pages'], self.MAX_PAGE)
        if not pages:
            msg = f'Não achei nada pra *{params["tags"]}* 🫣'
            raise MediaNotFoundError(msg)
        page = random.randint(1, pages)
        if page == 1:
            return first['gifs']
        return (await self._search({**params, 'page': page}))['gifs']

    async def _search(self, params: dict[str, Any]) -> dict[str, Any]:
        response = await self._get_search(params)
        # The temporary token lasts a day.
        if response.status_code == HTTPStatus.UNAUTHORIZED:
            self._token = None
            response = await self._get_search(params)
        response.raise_for_status()
        return response.json()

    async def _get_search(self, params: dict[str, Any]) -> httpx.Response:
        token = self._token or await self._fetch_token()
        return await HttpClient.get(
            f'{self.API_URL}/gifs/search',
            params=params,
            headers={'Authorization': f'Bearer {token}'},
            timeout=self.REQUEST_TIMEOUT_SECONDS,
        )

    async def _fetch_token(self) -> str:
        response = await HttpClient.get(
            f'{self.API_URL}/auth/temporary', timeout=self.REQUEST_TIMEOUT_SECONDS
        )
        response.raise_for_status()
        self._token = response.json()['token']
        return self._token

    @staticmethod
    def _points_to_minors(item: dict[str, Any]) -> bool:
        return MinorsFilter.flags('redgifs', [*item.get('tags', []), *item.get('niches', [])])
