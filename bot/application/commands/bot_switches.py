import asyncio
from collections.abc import Awaitable
from time import monotonic
from typing import ClassVar

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

from bot.domain.models.chats.switches import Switches
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import Platform
from bot.infrastructure.database.switch_store import SqlSwitchStore

logger = structlog.get_logger()


class BotSwitches:
    """The bot-wide switches, read from memory because every command asks for them.

    A database outage keeps the last copy, or everything on when there is none.
    """

    # A change made in the panel updates the copy at once. The reload is only for an edit
    # made in the table, and a shorter one would keep Neon awake past its monthly hours.
    RELOAD_SECONDS: ClassVar[int] = 3600
    RETRY_SECONDS: ClassVar[int] = 60
    # A chat hears once in a while that the bot is away, so another bot can't loop with it.
    NOTICE_SECONDS: ClassVar[int] = 6 * 3600

    def __init__(self, store: SqlSwitchStore, redis: Redis | None = None) -> None:
        self.current = Switches()
        self.store = store
        self._reload_at = 0.0
        self._redis = redis
        # Without it, a reload that read before a change could land after it.
        self._loading = asyncio.Lock()

    async def apply[T](self, change: Awaitable[T]) -> T:
        """Wait for a change to be saved, and make it count from the next message on."""
        result = await change
        await self.reload()
        return result

    async def reload(self) -> None:
        async with self._loading:
            try:
                self.current = await self.store.load()
            except (SQLAlchemyError, OSError) as error:
                logger.warning('switches_reload_failed', error=type(error).__name__)
                # Due at once: this may be the reading after a change.
                self._reload_at = 0.0
                return
            self._reload_at = monotonic() + self.RELOAD_SECONDS

    async def first_notice(self, notice: str, data: CommandData) -> bool:
        """Whether this chat hasn't been told yet, which counts as telling it."""
        if self._redis is None:
            return True
        key = f'notice:{notice}:{data.platform or Platform.WHATSAPP}:{data.jid}'
        try:
            return bool(await self._redis.set(key, 1, nx=True, ex=self.NOTICE_SECONDS))
        except RedisError as error:
            logger.warning('notice_not_sent', error=type(error).__name__)
            return False

    async def run(self) -> None:
        while True:
            if monotonic() >= self._reload_at:
                await self.reload()
            await asyncio.sleep(self.RETRY_SECONDS)
