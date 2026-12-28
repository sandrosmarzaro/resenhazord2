from uuid import UUID

from bot.application.announcements.announcement_audience import AnnouncementAudience, ServerFinder
from bot.application.announcements.announcement_calendar import AnnouncementCalendar
from bot.application.announcements.announcement_launcher import AnnouncementLauncher
from bot.application.announcements.announcement_route import AnnouncementRoute
from bot.application.announcements.announcement_trial import AnnouncementTrial
from bot.application.announcements.announcer import Announcer
from bot.domain.models.command.config import Platform
from bot.ports.storage.announcement_ports import AnnouncementStores


class Announcements:
    """Ties what was written to who gets it and to the task that sends it."""

    def __init__(
        self, stores: AnnouncementStores, audience: AnnouncementAudience, announcer: Announcer
    ) -> None:
        self.stores = stores
        self.audience = audience
        self.announcer = announcer
        self.launcher = AnnouncementLauncher(stores, audience, announcer)
        self.calendar = AnnouncementCalendar(stores, self.launcher)
        self.trial = AnnouncementTrial(stores.attachments)

    def register(
        self, platform: Platform, route: AnnouncementRoute, servers: ServerFinder | None = None
    ) -> None:
        self.audience.register(platform, servers)
        self.trial.register(platform, route.to_person)
        self.announcer.register(platform, route)

    async def retract(self, actor: str, announcement_id: UUID) -> bool:
        """Delete it for everyone, wherever the platform still lets."""
        started = await self.stores.ends.retract(actor, announcement_id)
        self.announcer.wake()
        return started
