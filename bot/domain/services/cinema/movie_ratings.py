import contextlib
from typing import ClassVar

from bot.ports.outside.http_port import HttpPort


class MovieRatings:
    """What the critics gave, from OMDb, or TMDB's own average when it has nothing."""

    OMDB_URL: ClassVar[str] = 'https://www.omdbapi.com/'
    OMDB_SOURCE_MAP: ClassVar[frozendict[str, str]] = frozendict(
        {
            'Internet Movie Database': 'imdb',
            'Rotten Tomatoes': 'rt',
            'Metacritic': 'metacritic',
        }
    )

    def __init__(self, http: HttpPort, *, tmdb_api_key: str = '', omdb_api_key: str = '') -> None:
        self._http = http
        self._tmdb_api_key = tmdb_api_key
        self._omdb_api_key = omdb_api_key

    async def of(self, media_type: str, item: dict, *, only_tmdb: bool) -> dict[str, str]:
        if not only_tmdb and self._omdb_api_key:
            with contextlib.suppress(Exception):
                if omdb_ratings := await self._from_omdb(media_type, item['id']):
                    return omdb_ratings
        if tmdb_avg := item.get('vote_average'):
            return {'tmdb': str(tmdb_avg)}
        return {}

    async def _from_omdb(self, media_type: str, tmdb_id: int) -> dict[str, str]:
        ext_url = f'https://api.themoviedb.org/3/{media_type}/{tmdb_id}/external_ids'
        ext_resp = await self._http.get(ext_url, params={'api_key': self._tmdb_api_key})
        ext_resp.raise_for_status()
        imdb_id = ext_resp.json().get('imdb_id')
        if not imdb_id:
            return {}

        omdb_resp = await self._http.get(
            self.OMDB_URL, params={'i': imdb_id, 'apikey': self._omdb_api_key}
        )
        omdb_resp.raise_for_status()
        data = omdb_resp.json()
        if data.get('Response') == 'False':
            return {}

        return self._parse_omdb_ratings(data.get('Ratings', []))

    def _parse_omdb_ratings(self, ratings: list[dict]) -> dict[str, str]:
        return {
            self.OMDB_SOURCE_MAP[r['Source']]: r['Value']
            for r in ratings
            if r.get('Source') in self.OMDB_SOURCE_MAP
        }
