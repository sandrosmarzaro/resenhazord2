import asyncio
from typing import ClassVar

import structlog
from sqlalchemy.exc import SQLAlchemyError

from bot.domain.commands.base import Platform
from bot.domain.models.switches import Flag, Maintenance, Switches
from bot.infrastructure.switch_store import SqlSwitchStore

logger = structlog.get_logger()


class BotSwitches:
    """The bot-wide switches, read from memory because every command asks for them.

    A database outage keeps the last copy, or everything on when there is none.
    """

    # A change made in the panel updates the copy at once. The reload is only for an edit
    # made in the table, and a shorter one would keep Neon awake past its monthly hours.
    RELOAD_SECONDS: ClassVar[int] = 3600
    RETRY_SECONDS: ClassVar[int] = 60

    def __init__(self, store: SqlSwitchStore) -> None:
        self.current = Switches()
        self._store = store
        # Without it, a reload that read before a change could land after it.
        self._loading = asyncio.Lock()

    async def set_flag(self, actor: str, flag: Flag) -> None:
        await self._store.set_flag(actor, flag)
        await self.reload()

    async def clear_flag(self, actor: str, name: str, platform: Platform) -> bool:
        cleared = await self._store.clear_flag(actor, name, platform)
        await self.reload()
        return cleared

    async def set_maintenance(self, actor: str, maintenance: Maintenance) -> None:
        await self._store.set_maintenance(actor, maintenance)
        await self.reload()

    async def reload(self) -> bool:
        async with self._loading:
            try:
                self.current = await self._store.load()
            except (SQLAlchemyError, OSError) as error:
                logger.warning('switches_reload_failed', error=type(error).__name__)
                return False
            return True

    async def run(self) -> None:
        while True:
            loaded = await self.reload()
            await asyncio.sleep(self.RELOAD_SECONDS if loaded else self.RETRY_SECONDS)
