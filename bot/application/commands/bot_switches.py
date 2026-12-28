import asyncio
from collections.abc import Awaitable
from time import monotonic
from typing import ClassVar

import structlog
from sqlalchemy.exc import SQLAlchemyError

from bot.domain.models.chats.switches import Switches
from bot.ports.storage.config_store_port import SwitchStorePort

logger = structlog.get_logger()


class BotSwitches:
    """The bot-wide switches, read from memory because every command asks for them.

    A database outage keeps the last copy, or everything on when there is none.
    """

    # Only for edits made in the table. A shorter one would keep Neon awake past its free hours.
    RELOAD_SECONDS: ClassVar[int] = 3600
    RETRY_SECONDS: ClassVar[int] = 60

    def __init__(self, store: SwitchStorePort) -> None:
        self.current = Switches()
        self.store = store
        self._reload_at = 0.0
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

    async def run(self) -> None:
        while True:
            if monotonic() >= self._reload_at:
                await self.reload()
            await asyncio.sleep(self.RETRY_SECONDS)
