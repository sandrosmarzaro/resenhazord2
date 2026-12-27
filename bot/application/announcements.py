from uuid import UUID

from bot.application.announcement_audience import AnnouncementAudience, ServerFinder
from bot.application.announcer import AnnouncementRoute, Announcer
from bot.domain.commands.base import Platform
from bot.domain.models.announcement import AnnouncementStatus
from bot.infrastructure.announcement_store import SqlAnnouncementStore


class AnnouncementNotSentError(Exception):
    """Raised when the announcement is gone, already started, or was edited meanwhile."""


class NobodyToTellError(Exception):
    """Raised when no chat on the chosen platforms takes announcements."""


class Announcements:
    """Ties what was written to who gets it and to the task that sends it."""

    def __init__(
        self, store: SqlAnnouncementStore, audience: AnnouncementAudience, announcer: Announcer
    ) -> None:
        self.store = store
        self.audience = audience
        self.announcer = announcer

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

    async def _start(self, actor: str, announcement_id: UUID) -> bool:
        announcement = await self.store.find(announcement_id)
        if announcement is None:
            return False
        if announcement.status is AnnouncementStatus.STOPPED:
            return await self.store.resume(actor, announcement_id)
        if announcement.status is not AnnouncementStatus.DRAFT:
            return False
        targets = await self.audience.of(announcement.platforms)
        if not targets:
            raise NobodyToTellError
        return await self.store.send(actor, announcement, targets)
