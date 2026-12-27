from http import HTTPStatus
from typing import Any

import httpx

from bot.ports.outside.http_port import HttpPort


class FipeClient:
    BASE_URL = 'https://parallelum.com.br/fipe/api/v1/carros/marcas'
    TIMEOUT = 8.0

    def __init__(self, http: HttpPort) -> None:
        self._http = http

    async def models(self, brand_code: str) -> list[dict[str, Any]]:
        response = await self._get(f'{brand_code}/modelos')
        response.raise_for_status()
        return response.json()['modelos']

    async def years(self, brand_code: str, model_code: int) -> list[dict[str, Any]]:
        response = await self._get(f'{brand_code}/modelos/{model_code}/anos')
        response.raise_for_status()
        return response.json()

    async def details(self, brand_code: str, model_code: int, year_code: str) -> dict[str, Any]:
        # A year FIPE has no price for answers 404 with an {"error": ...} body, which the
        # caller reads as "try the next year".
        response = await self._get(f'{brand_code}/modelos/{model_code}/anos/{year_code}')
        if response.status_code != HTTPStatus.NOT_FOUND:
            response.raise_for_status()
        return response.json()

    async def _get(self, path: str) -> httpx.Response:
        return await self._http.get(f'{self.BASE_URL}/{path}', timeout=self.TIMEOUT)
