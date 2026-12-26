import asyncio
from datetime import date, datetime
from typing import ClassVar
from zoneinfo import ZoneInfo

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

from bot.data.config_defaults import TOGGLABLE_SCOPES
from bot.domain.commands.base import CommandConfig, Platform
from bot.domain.models.chat_config import ChatKey, ChatType
from bot.domain.models.command_data import CommandData
from bot.domain.models.usage import Usage
from bot.infrastructure.usage_store import SqlUsageStore

logger = structlog.get_logger()


class UsageCounter:
    """Counts each group's commands in Redis and copies the day's totals to Postgres.

    A write per command would keep Neon awake all day, so the copy runs once an hour.
    """

    TIMEZONE: ClassVar[ZoneInfo] = ZoneInfo('America/Sao_Paulo')
    COPY_SECONDS: ClassVar[int] = 3600
    # A redelivery (ADR 0001) follows a crash within minutes; a day covers a long outage too.
    SEEN_SECONDS: ClassVar[int] = 86_400
    # Long enough for the copy to get through a Postgres outage.
    DAY_SECONDS: ClassVar[int] = 7 * 86_400
    _PENDING_DAYS: ClassVar[str] = 'usage_pending'
    _SEPARATOR: ClassVar[str] = '|'

    def __init__(self, redis: Redis, store: SqlUsageStore) -> None:
        self._redis = redis
        self._store = store
        # The loop keeps only a weak reference to a task.
        self._counting: set[asyncio.Task[None]] = set()

    def record(self, config: CommandConfig, data: CommandData) -> None:
        """Count in the background, so the reply never waits for a statistic."""
        # A private chat's id is a person's phone number, so only groups are counted.
        if not data.is_group or config.scope not in TOGGLABLE_SCOPES:
            return
        task = asyncio.create_task(self._count(config.name, data))
        self._counting.add(task)
        task.add_done_callback(self._counting.discard)

    async def run(self) -> None:
        while True:
            try:
                await self.copy()
            except (SQLAlchemyError, RedisError, OSError) as error:
                logger.warning('usage_copy_failed', error=type(error).__name__)
            await asyncio.sleep(self.COPY_SECONDS)

    async def copy(self) -> None:
        for raw_day in [day async for day in self._redis.sscan_iter(self._PENDING_DAYS)]:
            day = raw_day.decode()
            async with self._redis.pipeline() as pipeline:
                # A command counted after this marks the day again, for the next copy.
                pipeline.srem(self._PENDING_DAYS, day)
                pipeline.hgetall(self._day_key(day))
                _, totals = await pipeline.execute()
            try:
                usages = [self._usage(field, count) for field, count in totals.items()]
                await self._store.save(date.fromisoformat(day), usages)
            except BaseException:
                async with self._redis.pipeline() as pipeline:
                    pipeline.sadd(self._PENDING_DAYS, day)
                    await pipeline.execute()
                raise

    async def _count(self, command: str, data: CommandData) -> None:
        chat = self._SEPARATOR.join((data.platform or Platform.WHATSAPP, data.jid))
        try:
            if data.message_id and not await self._is_first(chat, data.message_id, command):
                return
            day = datetime.now(self.TIMEZONE).date().isoformat()
            async with self._redis.pipeline() as pipeline:
                pipeline.hincrby(self._day_key(day), f'{chat}{self._SEPARATOR}{command}', 1)
                pipeline.expire(self._day_key(day), self.DAY_SECONDS)
                pipeline.sadd(self._PENDING_DAYS, day)
                await pipeline.execute()
        except RedisError as error:
            logger.warning('usage_not_counted', error=type(error).__name__)

    async def _is_first(self, chat: str, message_id: str, command: str) -> bool:
        # The command is in the key because the agent may run several for one message.
        key = f'usage_seen:{chat}:{message_id}:{command}'
        return bool(await self._redis.set(key, 1, nx=True, ex=self.SEEN_SECONDS))

    @staticmethod
    def _day_key(day: str) -> str:
        return f'usage:{day}'

    @classmethod
    def _usage(cls, field: bytes, count: bytes) -> Usage:
        platform, native_id, command = field.decode().split(cls._SEPARATOR)
        return Usage(ChatKey(platform, native_id, ChatType.GROUP), command, int(count))
