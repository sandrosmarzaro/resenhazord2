from typing import ClassVar

from redis.asyncio import Redis

from bot.infrastructure.hit_counter import count_hit


class WriteLimit:
    MAX_WRITES: ClassVar[int] = 30
    SECONDS: ClassVar[int] = 60
    _KEY_PREFIX: ClassVar[str] = 'panel_write'

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def admits(self, sub: str) -> bool:
        writes = await count_hit(self._redis, f'{self._KEY_PREFIX}:{sub}', self.SECONDS)
        return writes <= self.MAX_WRITES
