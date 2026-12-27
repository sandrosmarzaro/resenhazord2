import asyncio
import time
from collections import Counter, defaultdict
from typing import ClassVar

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

from bot.data.telemetry.usage_fields import FIELD_SEPARATOR
from bot.domain.models.usage.command_health import CommandHealth

logger = structlog.get_logger()


class HealthLog:
    """How many runs of each command broke, and with what, by the hour in Redis."""

    HOUR_SECONDS: ClassVar[int] = 3600
    HOURS_IN_A_DAY: ClassVar[int] = 24
    MAX_DAYS: ClassVar[int] = 7
    KEPT_SECONDS: ClassVar[int] = (MAX_DAYS + 1) * HOURS_IN_A_DAY * HOUR_SECONDS

    def __init__(self, redis: Redis) -> None:
        self._redis = redis
        # The loop keeps only a weak reference to a task.
        self._writing: set[asyncio.Task[None]] = set()

    def record(self, command: str, failure: BaseException | None) -> None:
        """Count in the background, so the reply never waits for a statistic."""
        # What a library raised says more than the error the bot wraps it in. Only the type:
        # a message may carry a URL, and the error itself holds the command's media.
        error = type(failure.__cause__ or failure).__name__ if failure else ''
        task = asyncio.create_task(self._count(command, error))
        self._writing.add(task)
        task.add_done_callback(self._writing.discard)

    async def of_last(self, days: int) -> list[CommandHealth]:
        """The commands that broke the most first."""
        now = self._hour()
        async with self._redis.pipeline(transaction=False) as pipeline:
            for hour in range(now - days * self.HOURS_IN_A_DAY + 1, now + 1):
                pipeline.hgetall(self._key(hour))
            hours = await pipeline.execute()
        runs: Counter[str] = Counter()
        errors: defaultdict[str, Counter[str]] = defaultdict(Counter)
        for fields in hours:
            for field, count in fields.items():
                command, _, error = field.decode().partition(FIELD_SEPARATOR)
                runs[command] += int(count)
                if error:
                    errors[command][error] += int(count)
        listed = [self._health(name, total, errors[name]) for name, total in runs.items()]
        return sorted(listed, key=lambda one: (-one.failures, -one.runs, one.name))

    async def _count(self, command: str, error: str) -> None:
        key = self._key(self._hour())
        try:
            async with self._redis.pipeline() as pipeline:
                pipeline.hincrby(key, f'{command}{FIELD_SEPARATOR}{error}', 1)
                pipeline.expire(key, self.KEPT_SECONDS)
                await pipeline.execute()
        except RedisError as problem:
            logger.warning('health_not_counted', error=type(problem).__name__)

    @staticmethod
    def _health(name: str, runs: int, errors: Counter[str]) -> CommandHealth:
        common_error = errors.most_common(1)[0][0] if errors else None
        return CommandHealth(name, runs, errors.total(), common_error)

    @classmethod
    def _hour(cls) -> int:
        return int(time.time()) // cls.HOUR_SECONDS

    @staticmethod
    def _key(hour: int) -> str:
        return f'health:{hour}'
