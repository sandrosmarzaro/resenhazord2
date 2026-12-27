import random
from http import HTTPStatus
from pathlib import Path
from typing import Any, ClassVar

import httpx

from bot.data.adult.redgifs_media import RedGifsMedia
from bot.data.media.download_errors import FILE_TOO_LARGE_MESSAGE
from bot.domain.exceptions import (
    DownloadError,
    ExternalServiceError,
    MediaNotFoundError,
    ResponseTooLargeError,
)
from bot.domain.models.media.download_target import DownloadTarget
from bot.domain.services.adult.minors_filter import MinorsFilter
from bot.domain.services.media.mp4_remux import Mp4Remux
from bot.ports.outside.download_port import DownloadPort
from bot.ports.outside.http_port import HttpPort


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
    # Tags people also put on videos that aren't it. RedGifs files each item under its own.
    SEXUALITIES: ClassVar[frozenset[str]] = frozenset({'gay', 'lesbian', 'trans'})
    VIDEOS_ONLY = 'g'
    DOWNLOAD_SUFFIX = '.download'
    VIDEO_SUFFIX = '.mp4'

    def __init__(self, http: HttpPort, downloads: DownloadPort, mp4_remux: Mp4Remux) -> None:
        self._http = http
        self._downloads = downloads
        self._mp4_remux = mp4_remux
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

    async def download(self, video_url: str, target: DownloadTarget | None = None) -> bytes | Path:
        # WhatsApp rejects RedGifs' mp4 as is, so it goes remuxed, not as a URL. Both
        # files stay on disk: by reference, only the remuxed one's path comes back.
        target = target or DownloadTarget.for_reply()
        with target.file() as name:
            source = name.with_suffix(self.DOWNLOAD_SUFFIX)
            video = name.with_suffix(self.VIDEO_SUFFIX)
            await self._fetch(video_url, source, target.max_bytes)
            try:
                await self._mp4_remux.remux(source, video)
            finally:
                source.unlink()
            return target.keep(video)

    async def _fetch(self, video_url: str, file: Path, max_bytes: int) -> None:
        try:
            await self._downloads.download(
                video_url, file, max_bytes, timeout=self.REQUEST_TIMEOUT_SECONDS
            )
        except ResponseTooLargeError as error:
            raise DownloadError(FILE_TOO_LARGE_MESSAGE, detail=str(error)) from error

    async def _random_page(self, params: dict[str, Any]) -> list[dict[str, Any]]:
        # A page past the tag's last one is a 500, so the first page says how many there are.
        first = await self._search({**params, 'page': 1})
        pages = min(first['pages'], self.MAX_PAGE)
        tag = params['tags']
        not_found = MediaNotFoundError(f'Não achei nada pra *{tag}* 🫣')
        if not pages:
            raise not_found
        page = random.randint(1, pages)
        drawn = first if page == 1 else await self._search({**params, 'page': page})
        # A tag RedGifs doesn't know comes back with hundreds of unrelated items.
        relevant = self._relevant(drawn, tag) or self._relevant(first, tag)
        if not relevant:
            raise not_found
        return relevant

    @classmethod
    def _relevant(cls, page: dict[str, Any], tag: str) -> list[dict[str, Any]]:
        # RedGifs reads "redhead amateur" as two tags, so the words may be in different ones.
        words = set(tag.casefold().split())
        return [item for item in page['gifs'] if cls._is_about(item, words)]

    @classmethod
    def _is_about(cls, item: dict[str, Any], words: set[str]) -> bool:
        niches = [niche.replace('-', ' ') for niche in item.get('niches') or []]
        labels = ' '.join([*item.get('tags', []), *niches]).casefold()
        if not words <= set(labels.split()):
            return False
        sexuality = item.get('sexuality')
        return not sexuality or words & cls.SEXUALITIES <= set(sexuality)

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
        return await self._http.get(
            f'{self.API_URL}/gifs/search',
            params=params,
            headers={'Authorization': f'Bearer {token}'},
            timeout=self.REQUEST_TIMEOUT_SECONDS,
        )

    async def _fetch_token(self) -> str:
        response = await self._http.get(
            f'{self.API_URL}/auth/temporary', timeout=self.REQUEST_TIMEOUT_SECONDS
        )
        response.raise_for_status()
        self._token = response.json()['token']
        return self._token

    @staticmethod
    def _points_to_minors(item: dict[str, Any]) -> bool:
        return MinorsFilter.flags('redgifs', [*item.get('tags', []), *item.get('niches', [])])
