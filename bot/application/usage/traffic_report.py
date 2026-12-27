from typing import ClassVar

from redis.asyncio import Redis

from bot.domain.models.usage.traffic import Traffic
from bot.infrastructure.usage.cloudflare_analytics import CloudflareAnalytics


class TrafficReport:
    """Keeps each answer for a while, since a page load costs Cloudflare several queries."""

    TTL_SECONDS: ClassVar[int] = 600
    _KEY_PREFIX: ClassVar[str] = 'traffic'

    def __init__(self, analytics: CloudflareAnalytics, redis: Redis) -> None:
        self._analytics = analytics
        self._redis = redis

    async def of_last(self, days: int) -> Traffic:
        key = f'{self._KEY_PREFIX}:{days}'
        if stored := await self._redis.get(key):
            return Traffic.model_validate_json(stored)
        traffic = await self._analytics.traffic(days)
        await self._redis.set(key, traffic.model_dump_json(), ex=self.TTL_SECONDS)
        return traffic
