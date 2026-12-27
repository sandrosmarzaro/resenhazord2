from datetime import date, datetime, timedelta
from typing import ClassVar

from pydantic import TypeAdapter
from redis.asyncio import Redis

from bot.application.usage.usage_copy import COPY_SECONDS
from bot.application.usage.usage_counter import UsageCounter
from bot.domain.models.chats.chat_config import ChatKey
from bot.domain.models.command.config import CommandScope
from bot.domain.models.usage.traffic import Tally
from bot.domain.shared.command_registry import CommandRegistry
from bot.infrastructure.usage.usage_store import SqlUsageStore


class UsageReport:
    PUBLIC_DAYS: ClassVar[int] = 30
    PUBLIC_SIZE: ClassVar[int] = 10
    # As often as the counts reach Postgres. Anyone can ask, so the answer is kept.
    PUBLIC_TTL_SECONDS: ClassVar[int] = COPY_SECONDS
    _PUBLIC_KEY: ClassVar[str] = 'usage_ranking'
    _TALLIES: ClassVar[TypeAdapter[list[Tally]]] = TypeAdapter(list[Tally])

    def __init__(self, store: SqlUsageStore, registry: CommandRegistry, redis: Redis) -> None:
        self._store = store
        self._registry = registry
        self._redis = redis

    async def of_chat(self, chat: ChatKey, days: int | None) -> list[Tally]:
        return await self._store.ranking(self._since(days), chat)

    async def public(self) -> list[Tally]:
        """The most used commands over all groups, without the adult ones."""
        if stored := await self._redis.get(self._PUBLIC_KEY):
            return self._TALLIES.validate_json(stored)
        ranking = await self._store.ranking(self._since(self.PUBLIC_DAYS))
        top = [tally for tally in ranking if self._is_public(tally.name)][: self.PUBLIC_SIZE]
        await self._redis.set(
            self._PUBLIC_KEY, self._TALLIES.dump_json(top), ex=self.PUBLIC_TTL_SECONDS
        )
        return top

    def _is_public(self, name: str) -> bool:
        command = self._registry.get_by_name(name)
        return command is not None and command.config.scope is CommandScope.PUBLIC

    @staticmethod
    def _since(days: int | None) -> date:
        if days is None:
            return date.min
        return datetime.now(UsageCounter.TIMEZONE).date() - timedelta(days=days - 1)
