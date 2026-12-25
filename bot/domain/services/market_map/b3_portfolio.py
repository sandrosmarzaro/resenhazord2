import base64
import json
from typing import Any

import httpx

from bot.data.market_map import (
    B3_PORTFOLIO_QUERY,
    B3_PORTFOLIO_URL,
    B3_SECTORS,
    MARKET_MAP_UNAVAILABLE,
)
from bot.domain.exceptions import ExternalServiceError
from bot.domain.models.market_map import B3Paper
from bot.infrastructure.http_client import HttpClient


class B3Portfolio:
    @classmethod
    async def papers(cls, index: str) -> tuple[B3Paper, ...]:
        query = json.dumps({**B3_PORTFOLIO_QUERY, 'index': index})
        url = B3_PORTFOLIO_URL.format(query=base64.b64encode(query.encode()).decode())
        try:
            response = await HttpClient.get(url)
            response.raise_for_status()
            return tuple(cls._paper(result) for result in response.json()['results'])
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
            raise ExternalServiceError(MARKET_MAP_UNAVAILABLE, detail=repr(error)) from error

    @staticmethod
    def _paper(result: dict[str, Any]) -> B3Paper:
        # "Cons N  Básico / Alimentos Processados": the sector is before the slash.
        segment = ' '.join(result['segment'].split('/')[0].split())
        return B3Paper(
            ticker=result['cod'],
            company=result['asset'].strip(),
            sector=B3_SECTORS.get(segment, segment),
            weight=float(result['part'].replace('.', '').replace(',', '.')),
        )
