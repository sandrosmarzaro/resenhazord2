import asyncio
from collections.abc import Mapping
from datetime import date, datetime
from typing import ClassVar
from zoneinfo import ZoneInfo

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

from bot.data.bot.config_defaults import TOGGLABLE_SCOPES
from bot.domain.models.chats.chat_config import ChatKey, ChatType
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import CommandConfig, Platform
from bot.domain.models.usage.usage import Usage
from bot.infrastructure.usage.pending_tally import PendingTally
from bot.infrastructure.usage.usage_store import SqlUsageStore

logger = structlog.get_logger()


class UsageCounter:
    """Counts each group's commands by day."""

    TIMEZONE: ClassVar[ZoneInfo] = ZoneInfo('America/Sao_Paulo')
    # A redelivery (ADR 0001) follows a crash within minutes; a day covers a long outage too.
    SEEN_SECONDS: ClassVar[int] = 86_400
    _SEPARATOR: ClassVar[str] = '|'

    def __init__(self, redis: Redis, store: SqlUsageStore) -> None:
        self._redis = redis
        self._store = store
        self._pending = PendingTally(redis, 'usage')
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

    async def copy(self) -> None:
        await self._pending.copy(self._save)

    async def _save(self, day: str, totals: Mapping[str, int]) -> None:
        usages = [self._usage(field, count) for field, count in totals.items()]
        await self._store.save(date.fromisoformat(day), usages)

    async def _count(self, command: str, data: CommandData) -> None:
        chat = self._SEPARATOR.join((data.platform or Platform.WHATSAPP, data.jid))
        try:
            if data.message_id and not await self._is_first(chat, data.message_id, command):
                return
            day = datetime.now(self.TIMEZONE).date().isoformat()
            await self._pending.add(day, self._SEPARATOR.join((chat, command)))
        except RedisError as error:
            logger.warning('usage_not_counted', error=type(error).__name__)

    async def _is_first(self, chat: str, message_id: str, command: str) -> bool:
        # The command is in the key because the agent may run several for one message.
        key = f'usage_seen:{chat}:{message_id}:{command}'
        return bool(await self._redis.set(key, 1, nx=True, ex=self.SEEN_SECONDS))

    @classmethod
    def _usage(cls, field: str, count: int) -> Usage:
        platform, native_id, command = field.split(cls._SEPARATOR)
        return Usage(ChatKey(platform, native_id, ChatType.GROUP), command, count)
