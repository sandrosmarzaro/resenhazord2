import asyncio
import contextlib
from datetime import UTC, datetime
from typing import ClassVar
from uuid import UUID

import structlog

from bot.application.announcements.announcement_audience import AnnouncementAudience, ServerFinder
from bot.application.announcements.announcement_route import AnnouncementRoute
from bot.application.announcements.announcer import Announcer
from bot.domain.models.chats.announcement import Announcement, AnnouncementStatus
from bot.domain.models.command.config import Platform
from bot.ports.storage.announcement_ports import AnnouncementStores

logger = structlog.get_logger()


class AnnouncementNotSentError(Exception):
    """Raised when the announcement is gone, already started, or was edited meanwhile."""


class NobodyToTellError(Exception):
    """Raised when no chat on the chosen platforms takes announcements."""


class Announcements:
    """Ties what was written to who gets it and to the task that sends it."""

    _STARTABLE: ClassVar[frozenset[AnnouncementStatus]] = frozenset(
        {AnnouncementStatus.DRAFT, AnnouncementStatus.SCHEDULED}
    )

    def __init__(
        self, stores: AnnouncementStores, audience: AnnouncementAudience, announcer: Announcer
    ) -> None:
        self.stores = stores
        self.audience = audience
        self.announcer = announcer
        # Set at first, to read what was scheduled before a restart.
        self._changed = asyncio.Event()
        self._changed.set()

    def register(
        self, platform: Platform, route: AnnouncementRoute, servers: ServerFinder | None = None
    ) -> None:
        self.audience.register(platform, servers)
        self.announcer.register(platform, route)

    async def send(self, actor: str, announcement_id: UUID) -> None:
        """Start it, or go on with one that was stopped."""
        if not await self._start(actor, announcement_id):
            raise AnnouncementNotSentError
        self.announcer.wake()

    async def schedule(self, actor: str, announcement_id: UUID, moment: datetime | None) -> bool:
        """Leave a draft to start by itself at a moment, or take that back."""
        changed = await self.stores.starts.schedule(actor, announcement_id, moment)
        self._changed.set()
        return changed

    async def retract(self, actor: str, announcement_id: UUID) -> bool:
        """Delete it for everyone, wherever the platform still lets."""
        started = await self.stores.ends.retract(actor, announcement_id)
        self.announcer.wake()
        return started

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
        for following in await self.stores.reader.scheduled():
            due = following.scheduled_for
            left = (due - datetime.now(UTC)).total_seconds() if due else 0
            if left > 0:
                return min(wait or left, left)
            try:
                # As it was read: cancelled or changed since then, the store refuses it.
                await self._start_draft(Announcer.ACTOR, following)
                self.announcer.wake()
            except NobodyToTellError:
                logger.warning('announcement_without_audience')
                await self.stores.starts.schedule(Announcer.ACTOR, following.id, None)
            except Exception:
                # One platform being away doesn't hold what goes to the others.
                logger.warning('announcement_not_started', exc_info=True)
                wait = Announcer.RETRY_SECONDS
        return wait

    async def _start(self, actor: str, announcement_id: UUID) -> bool:
        announcement = await self.stores.reader.find(announcement_id)
        if announcement is None:
            return False
        if announcement.status is AnnouncementStatus.STOPPED:
            return await self.stores.starts.resume(actor, announcement_id)
        if announcement.status not in self._STARTABLE:
            return False
        return await self._start_draft(actor, announcement)

    async def _start_draft(self, actor: str, announcement: Announcement) -> bool:
        targets = await self.audience.of(announcement.platforms)
        if not targets:
            raise NobodyToTellError
        return await self.stores.starts.send(actor, announcement, targets)
