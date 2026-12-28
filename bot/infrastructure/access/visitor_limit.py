from typing import ClassVar

from redis.asyncio import Redis

from bot.domain.services.visitor import visitor_of
from bot.infrastructure.access.hit_counter import count_hit
from bot.infrastructure.access.write_limit import Quota


class VisitorLimit:
    """How much the chat on the home may be used, by one visitor and by all of them."""

    BURST: ClassVar[Quota] = Quota('web_chat_burst', writes=10, seconds=600)
    DAY: ClassVar[Quota] = Quota('web_chat_day', writes=100, seconds=86_400)
    SITE: ClassVar[Quota] = Quota('web_chat_site', writes=2000, seconds=86_400)
    CHECKS: ClassVar[Quota] = Quota('web_chat_check', writes=20, seconds=600)

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def refuses(self, address: str) -> Quota | None:
        """The limit a visitor went over, if any. It counts what it admits."""
        visitor = visitor_of(address)
        # The site last, so who is refused spends nothing of the others'.
        for quota, who in ((self.BURST, visitor), (self.DAY, visitor), (self.SITE, 'all')):
            if await self._is_over(quota, who):
                return quota
        return None

    async def admits_check(self, address: str) -> bool:
        return not await self._is_over(self.CHECKS, visitor_of(address))

    async def _is_over(self, quota: Quota, who: str) -> bool:
        hits = await count_hit(self._redis, f'{quota.key_prefix}:{who}', quota.seconds)
        return hits > quota.writes
