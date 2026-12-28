import asyncio
import contextlib
from datetime import UTC, datetime
from uuid import UUID

import structlog

from bot.application.announcements.announcement_launcher import (
    AnnouncementLauncher,
    NobodyToTellError,
)
from bot.application.announcements.announcer import Announcer
from bot.ports.storage.announcement_ports import AnnouncementStores

logger = structlog.get_logger()


class AnnouncementCalendar:
    """Starts each announcement at the moment it was left for."""

    def __init__(self, stores: AnnouncementStores, launcher: AnnouncementLauncher) -> None:
        self._stores = stores
        self._launcher = launcher
        # Set at first, to read what was scheduled before a restart.
        self._changed = asyncio.Event()
        self._changed.set()

    async def schedule(self, actor: str, announcement_id: UUID, moment: datetime | None) -> bool:
        """Leave a draft to start by itself at a moment, or take that back."""
        changed = await self._stores.starts.schedule(actor, announcement_id, moment)
        self._changed.set()
        return changed

    async def run(self) -> None:
        """Start the scheduled ones. Nothing reads the database while there is none."""
        wait: float | None = None
        while True:
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(wait):
                    await self._changed.wait()
            self._changed.clear()
            try:
                wait = await self._start_due()
            except Exception:
                logger.warning('announcement_not_started', exc_info=True)
                wait = Announcer.RETRY_SECONDS

    async def _start_due(self) -> float | None:
        """Start what is due, and tell the seconds until the next one."""
        wait = None
        for following in await self._stores.reader.scheduled():
            due = following.scheduled_for
            left = (due - datetime.now(UTC)).total_seconds() if due else 0
            if left > 0:
                return min(wait or left, left)
            try:
                await self._launcher.start(Announcer.ACTOR, following)
            except NobodyToTellError:
                logger.warning('announcement_without_audience')
                await self._stores.starts.schedule(Announcer.ACTOR, following.id, None, was=due)
            except Exception:
                # One platform being away doesn't hold what goes to the others.
                logger.warning('announcement_not_started', exc_info=True)
                wait = Announcer.RETRY_SECONDS
        return wait
