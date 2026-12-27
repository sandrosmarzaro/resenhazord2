from dataclasses import dataclass
from typing import Any

from bot.ports.outside.http_port import HttpPort


@dataclass(frozen=True)
class WikiPage:
    title: str
    thumbnail: str | None


class WikimediaClient:
    WIKIPEDIA_API = 'https://en.wikipedia.org/w/api.php'
    COMMONS_API = 'https://commons.wikimedia.org/w/api.php'
    USER_AGENT = 'ResenhazordBot/2.0 (https://github.com/sandrosmarzaro/resenhazord2)'
    SEARCH_TIMEOUT = 8.0
    DOWNLOAD_TIMEOUT = 12.0
    THUMBNAIL_SIZE = 640
    FILE_NAMESPACE = 6

    def __init__(self, http: HttpPort) -> None:
        self._http = http

    async def search_wikipedia(self, search: str) -> WikiPage:
        return await self._first_page(self.WIKIPEDIA_API, {'gsrsearch': search})

    async def search_commons_files(self, search: str) -> WikiPage:
        params = {'gsrsearch': search, 'gsrnamespace': str(self.FILE_NAMESPACE)}
        return await self._first_page(self.COMMONS_API, params)

    async def download(self, url: str) -> bytes:
        return await self._http.get_buffer(
            url, timeout=self.DOWNLOAD_TIMEOUT, headers={'User-Agent': self.USER_AGENT}
        )

    async def _first_page(self, api: str, search_params: dict[str, str]) -> WikiPage:
        params = {
            'action': 'query',
            'generator': 'search',
            **search_params,
            'gsrlimit': '1',
            'prop': 'pageimages',
            'pithumbsize': str(self.THUMBNAIL_SIZE),
            'format': 'json',
        }
        response = await self._http.get(
            api, params=params, timeout=self.SEARCH_TIMEOUT, headers={'User-Agent': self.USER_AGENT}
        )
        data = response.json()
        pages: dict[str, Any] = (data.get('query') or {}).get('pages') or {}
        first: dict[str, Any] = next(iter(pages.values()), {})
        return WikiPage(
            title=first.get('title', ''),
            thumbnail=(first.get('thumbnail') or {}).get('source'),
        )
