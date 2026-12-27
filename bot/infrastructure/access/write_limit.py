from dataclasses import dataclass
from typing import ClassVar

from redis.asyncio import Redis

from bot.infrastructure.access.hit_counter import count_hit


@dataclass(frozen=True)
class Quota:
    key_prefix: str
    writes: int
    seconds: int


class WriteLimit:
    CHANGES: ClassVar[Quota] = Quota('panel_write', writes=30, seconds=60)
    SUGGESTIONS: ClassVar[Quota] = Quota('panel_suggestion', writes=20, seconds=86_400)
    GROUPS: ClassVar[Quota] = Quota('panel_groups', writes=30, seconds=60)

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def admits(self, sub: str, quota: Quota) -> bool:
        writes = await count_hit(self._redis, f'{quota.key_prefix}:{sub}', quota.seconds)
        return writes <= quota.writes
