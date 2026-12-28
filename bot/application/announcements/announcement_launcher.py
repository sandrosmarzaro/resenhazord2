from typing import ClassVar
from uuid import UUID

from bot.application.announcements.announcement_audience import AnnouncementAudience
from bot.application.announcements.announcer import Announcer
from bot.domain.models.chats.announcement import Announcement, AnnouncementStatus
from bot.ports.storage.announcement_ports import AnnouncementStores


class AnnouncementNotSentError(Exception):
    """Raised when the announcement is gone, already started, or was edited meanwhile."""


class NobodyToTellError(Exception):
    """Raised when no chat on the chosen platforms takes announcements."""


class AnnouncementLauncher:
    """Chooses who gets an announcement and hands it to the task that sends it."""

    _STARTABLE: ClassVar[frozenset[AnnouncementStatus]] = frozenset(
        {AnnouncementStatus.DRAFT, AnnouncementStatus.SCHEDULED}
    )

    def __init__(
        self, stores: AnnouncementStores, audience: AnnouncementAudience, announcer: Announcer
    ) -> None:
        self._stores = stores
        self._audience = audience
        self._announcer = announcer

    async def send(self, actor: str, announcement_id: UUID) -> None:
        """Start it, or go on with one that was stopped."""
        if not await self._start(actor, announcement_id):
            raise AnnouncementNotSentError

    async def start(self, actor: str, announcement: Announcement) -> bool:
        """Start a draft as it was read. The store refuses one that changed since then."""
        targets = await self._audience.of(announcement.platforms)
        if not targets:
            raise NobodyToTellError
        started = await self._stores.starts.send(actor, announcement, targets)
        self._announcer.wake()
        return started

    async def _start(self, actor: str, announcement_id: UUID) -> bool:
        announcement = await self._stores.reader.find(announcement_id)
        if announcement is None:
            return False
        if announcement.status is AnnouncementStatus.STOPPED:
            resumed = await self._stores.starts.resume(actor, announcement_id)
            self._announcer.wake()
            return resumed
        if announcement.status not in self._STARTABLE:
            return False
        return await self.start(actor, announcement)
