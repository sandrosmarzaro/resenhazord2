import asyncio
import contextlib
from collections import defaultdict
from collections.abc import Awaitable, Callable
from typing import ClassVar
from uuid import UUID

import structlog

from bot.application.announcements.announcement_pace import SessionLostError
from bot.application.announcements.announcement_route import (
    AnnouncementRoute,
    AnnouncementSender,
    new_message_id,
)
from bot.domain.models.chats.announcement import (
    Announcement,
    Attachment,
    Delivery,
    DeliveryStatus,
    Notice,
    PersonRefusedError,
    StopReason,
)
from bot.domain.models.command.config import Platform
from bot.infrastructure.announcements.announcement_store import SqlAnnouncementStore
from bot.infrastructure.announcements.delivery_store import SqlDeliveryStore

logger = structlog.get_logger()


class NotShownError(Exception):
    """Raised when the platform didn't take the test message."""


class Announcer:
    """Sends the announcements, one chat at a time on each platform (ADR 0019)."""

    ACTOR: ClassVar[str] = 'bot'
    MAX_FAILURES: ClassVar[int] = 5
    SEND_SECONDS: ClassVar[int] = 90
    RETRY_SECONDS: ClassVar[int] = 60
    # Deleting isn't what gets a number banned, but all at once would still look odd.
    RETRACT_PAUSE_SECONDS: ClassVar[int] = 3

    def __init__(
        self,
        announcements: SqlAnnouncementStore,
        deliveries: SqlDeliveryStore,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._announcements = announcements
        self._deliveries = deliveries
        self._sleep = sleep
        self._platforms: dict[Platform, AnnouncementRoute] = {}
        self._awake: dict[Platform, asyncio.Event] = {
            platform: asyncio.Event() for platform in Platform if platform is not Platform.ALL
        }
        self._failures: defaultdict[Platform, int] = defaultdict(int)
        self._attachment: tuple[UUID, Attachment | None] | None = None

    def register(self, platform: Platform, route: AnnouncementRoute) -> None:
        self._platforms[platform] = route
        self._awake[platform].set()

    def wake(self) -> None:
        """There may be something new to send. Nothing looks for it otherwise."""
        for awake in self._awake.values():
            awake.set()

    async def send_test(self, platform: Platform, person: str, announcement: Announcement) -> None:
        """Show the message to one person, outside the pace and the count of the day."""
        try:
            attachment = await self._deliveries.attachment(announcement.id)
            async with asyncio.timeout(self.SEND_SECONDS):
                await self._platforms[platform].to_person(
                    person, Notice(announcement.text, new_message_id(), attachment)
                )
        except Exception as error:
            logger.warning('announcement_test_failed', platform=platform, exc_info=True)
            raise NotShownError from error

    async def run(self) -> None:
        async with asyncio.TaskGroup() as lanes:
            for platform in self._awake:
                lanes.create_task(self._lane(platform))

    async def _lane(self, platform: Platform) -> None:
        while True:
            await self._awake[platform].wait()
            self._awake[platform].clear()
            if platform not in self._platforms:
                continue
            try:
                await self._deliveries.recover(platform)
                working = True
                while working:
                    working = await self._work(platform)
            except Exception:
                logger.warning('announcements_interrupted', platform=platform, exc_info=True)
                self._awake[platform].set()
                await self._sleep(self.RETRY_SECONDS)

    async def _work(self, platform: Platform) -> bool:
        """Do one thing. False when there is nothing to do."""
        if message := await self._deliveries.next_retraction(platform):
            await self._retract(platform, message)
            return True
        if announcement := await self._deliveries.next_announcement(platform):
            await self._advance(platform, announcement)
            return True
        return False

    async def _retract(self, platform: Platform, message: Delivery) -> None:
        status, error = DeliveryStatus.RETRACTED, None
        try:
            async with asyncio.timeout(self.SEND_SECONDS):
                await self._platforms[platform].retract(message.chat, message.message_id)
        except Exception as failure:
            status, error = DeliveryStatus.KEPT, type(failure).__name__
            logger.warning('announcement_not_retracted', platform=platform, exc_info=True)
        await self._deliveries.finish(message, status, message_id=message.message_id, error=error)
        await self._sleep(self.RETRACT_PAUSE_SECONDS)

    async def _rest(self, platform: Platform, seconds: float) -> None:
        """Wait, or until something changes: a stop, or one to delete."""
        awake = self._awake[platform]
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(seconds):
                await awake.wait()
        awake.clear()

    async def _attached(self, announcement: UUID) -> Attachment | None:
        if self._attachment is None or self._attachment[0] != announcement:
            self._attachment = announcement, await self._deliveries.attachment(announcement)
        return self._attachment[1]

    async def _advance(self, platform: Platform, announcement: UUID) -> None:
        route = self._platforms[platform]
        try:
            hold = await route.pace.hold()
        except SessionLostError:
            await self._stop(announcement, StopReason.SESSION_LOST)
            return
        if hold:
            await self._rest(platform, hold)
            return
        # Read first: once claimed, a chat that wasn't reached is never tried again.
        await self._attached(announcement)
        delivery = await self._deliveries.claim(platform, new_message_id())
        if delivery is None:
            return
        sender = route.to_person if delivery.is_person else route.to_group
        await self._deliver(platform, sender, delivery)
        await self._sleep(route.pace.pause())

    async def _deliver(
        self, platform: Platform, sender: AnnouncementSender, delivery: Delivery
    ) -> None:
        message_id, error, refused = delivery.message_id, None, False
        status = DeliveryStatus.SENT
        notice = Notice(delivery.text, message_id, await self._attached(delivery.announcement_id))
        try:
            async with asyncio.timeout(self.SEND_SECONDS):
                message_id = await sender(delivery.chat, notice)
        except TimeoutError:
            status, error = DeliveryStatus.UNKNOWN, TimeoutError.__name__
        except Exception as failure:
            status, error = DeliveryStatus.FAILED, type(failure).__name__
            refused = delivery.is_person and isinstance(failure, PersonRefusedError)
            logger.warning('announcement_not_delivered', platform=platform, exc_info=True)
        await self._deliveries.finish(delivery, status, message_id=message_id, error=error)
        # Whoever blocked the bot can't stop it for everyone.
        if refused:
            return
        sent = status is DeliveryStatus.SENT
        self._failures[platform] = 0 if sent else self._failures[platform] + 1
        if self._failures[platform] >= self.MAX_FAILURES:
            self._failures[platform] = 0
            await self._stop(delivery.announcement_id, StopReason.FAILURES)

    async def _stop(self, announcement: UUID, reason: StopReason) -> None:
        await self._announcements.stop(self.ACTOR, announcement, reason)
        logger.warning('announcement_stopped', reason=reason)
