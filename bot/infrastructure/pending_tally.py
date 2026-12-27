import contextlib
from collections.abc import Awaitable, Callable, Mapping
from typing import ClassVar

from redis.asyncio import Redis
from redis.exceptions import WatchError


class PendingTally:
    """Counts kept in Redis by period until they are copied to Postgres.

    A write per command would keep Neon awake all day, so the copy runs once an hour.
    """

    # Long enough for the copy to get through a Postgres outage.
    KEPT_SECONDS: ClassVar[int] = 7 * 86_400

    def __init__(self, redis: Redis, name: str) -> None:
        self._redis = redis
        self._name = name
        self._pending = f'{name}_pending'

    async def add(self, period: str, field: str) -> None:
        key = self._key(period)
        async with self._redis.pipeline() as pipeline:
            pipeline.hincrby(key, field, 1)
            pipeline.expire(key, self.KEPT_SECONDS)
            pipeline.sadd(self._pending, period)
            await pipeline.execute()

    async def copy(self, save: Callable[[str, Mapping[str, int]], Awaitable[None]]) -> None:
        """Give each changed period's totals to save, which may see the same ones twice."""
        for raw_period in [period async for period in self._redis.sscan_iter(self._pending)]:
            period = raw_period.decode()
            key = self._key(period)
            async with self._redis.pipeline() as pipeline:
                await pipeline.watch(key)
                fields = self._redis.hscan_iter(key)
                await save(period, {field.decode(): int(count) async for field, count in fields})
                pipeline.multi()
                pipeline.srem(self._pending, period)
                # Something counted since the read leaves the period pending for the next copy.
                with contextlib.suppress(WatchError):
                    await pipeline.execute()

    def _key(self, period: str) -> str:
        return f'{self._name}:{period}'
