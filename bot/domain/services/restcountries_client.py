import time

from bot.ports.outside.http_port import HttpPort


class RestCountriesClient:
    BASE_URL = 'https://api.restcountries.com/countries/v5'
    RESPONSE_FIELDS = (
        'names,flag,capitals,region,subregion,population,area,'
        'languages,currencies,timezones,coordinates,calling_codes,borders,cars'
    )
    PAGE_SIZE = 100
    CACHE_TTL_SECONDS = 86400

    def __init__(self, http: HttpPort, restcountries_api_key: str) -> None:
        self._http = http
        self._api_key = restcountries_api_key
        self._cache: list[dict] | None = None
        self._cache_expiry = 0.0

    async def fetch(self) -> list[dict]:
        now = time.monotonic()
        if self._cache is not None and now < self._cache_expiry:
            return self._cache
        countries = await self._fetch_all()
        self._cache = countries
        self._cache_expiry = now + self.CACHE_TTL_SECONDS
        return countries

    async def _fetch_all(self) -> list[dict]:
        countries: list[dict] = []
        offset = 0
        while True:
            page = await self._fetch_page(offset)
            countries.extend(page)
            if len(page) < self.PAGE_SIZE:
                return countries
            offset += self.PAGE_SIZE

    async def _fetch_page(self, offset: int) -> list[dict]:
        url = (
            f'{self.BASE_URL}?response_fields={self.RESPONSE_FIELDS}'
            f'&limit={self.PAGE_SIZE}&offset={offset}'
        )
        headers = {'Authorization': f'Bearer {self._api_key}'}
        response = await self._http.get(url, headers=headers)
        response.raise_for_status()
        return response.json()['data']['objects']
