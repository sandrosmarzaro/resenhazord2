"""Best-rated players per position from the EA Sports FC ratings API, cached in memory."""

import asyncio
from datetime import UTC, datetime
from typing import Any, ClassVar

from bot.data.football.fifa_ratings import (
    FIFA_CARD_PREFIX,
    FIFA_MEN_GENDER,
    FIFA_PAGE_SIZE,
    FIFA_POSITION_IDS,
    FIFA_RATINGS_TTL,
    FIFA_RATINGS_URL,
)
from bot.domain.exceptions import ExternalServiceError
from bot.domain.models.football import FifaPlayer
from bot.ports.outside.http_port import HttpPort


class FifaRatings:
    _TTL: ClassVar = FIFA_RATINGS_TTL

    def __init__(self, http: HttpPort) -> None:
        self._http = http
        self._cache: dict[str | None, tuple[datetime, list[FifaPlayer]]] = {}

    async def role_pools(self, roles: set[str]) -> dict[str, list[FifaPlayer]]:
        ordered = sorted(roles)
        pools = await asyncio.gather(*(self._players(role) for role in ordered))
        return dict(zip(ordered, pools, strict=True))

    async def top(self) -> list[FifaPlayer]:
        return await self._players(None)

    async def _players(self, role: str | None) -> list[FifaPlayer]:
        cached = self._cache.get(role)
        if cached and datetime.now(UTC) - cached[0] < self._TTL:
            return cached[1]
        position = {'position': FIFA_POSITION_IDS[role]} if role else {}
        response = await self._http.get(
            FIFA_RATINGS_URL,
            params={
                'limit': FIFA_PAGE_SIZE,
                'offset': 0,
                'gender': FIFA_MEN_GENDER,
                'locale': 'en',
                **position,
            },
        )
        response.raise_for_status()
        players = [self._player(item) for item in response.json()['items']]
        if not players:
            msg = 'Os ratings do EA FC não responderam agora. Tenta mais tarde! ⚽'
            raise ExternalServiceError(msg)
        self._cache[role] = (datetime.now(UTC), players)
        return players

    @staticmethod
    def _player(item: dict[str, Any]) -> FifaPlayer:
        return FifaPlayer(
            name=item['commonName'] or f'{item["firstName"]} {item["lastName"]}',
            overall=item['overallRating'],
            card_url=_trusted(item['shieldUrl']),
        )


def _trusted(url: str) -> str:
    return url if url.startswith(FIFA_CARD_PREFIX) else ''
