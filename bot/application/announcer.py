import asyncio
import secrets
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import ClassVar
from uuid import UUID

import structlog

from bot.application.announcement_pace import Pace, SessionLostError
from bot.domain.commands.base import Platform
from bot.domain.models.announcement import Delivery, DeliveryStatus, StopReason
from bot.infrastructure.announcement_store import SqlAnnouncementStore
from bot.infrastructure.delivery_store import SqlDeliveryStore

logger = structlog.get_logger()

# Sends to a chat and tells the message's id. A TimeoutError says it may have arrived, and
# any other error that it surely didn't.
type AnnouncementSender = Callable[[str, str, str], Awaitable[str]]


class NotShownError(Exception):
    """Raised when the platform didn't take the test message."""


@dataclass(frozen=True)
class AnnouncementRoute:
    """How announcements leave on one platform."""

    to_group: AnnouncementSender
    to_person: AnnouncementSender
    pace: Pace


class Announcer:
    """Sends the announcements, one chat at a time on each platform (ADR 0019)."""

    # Who the audit names when it stops by itself.
    ACTOR: ClassVar[str] = 'bot'
    MAX_FAILURES: ClassVar[int] = 5
    SEND_SECONDS: ClassVar[int] = 90
    RETRY_SECONDS: ClassVar[int] = 60
    # How WhatsApp Web's own message ids look.
    _ID_PREFIX: ClassVar[str] = '3EB0'
    _ID_BYTES: ClassVar[int] = 9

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

    def register(self, platform: Platform, route: AnnouncementRoute) -> None:
        self._platforms[platform] = route
        self._awake[platform].set()

    def wake(self) -> None:
        """There may be something new to send. Nothing looks for it otherwise."""
        for awake in self._awake.values():
            awake.set()

    async def send_test(self, platform: Platform, person: str, text: str) -> None:
        """Show the message to one person, outside the pace and the count of the day."""
        try:
            async with asyncio.timeout(self.SEND_SECONDS):
                await self._platforms[platform].to_person(person, text, self._new_id())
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
                while announcement := await self._deliveries.next_announcement(platform):
                    await self._advance(platform, announcement)
            except Exception:
                logger.warning('announcements_interrupted', platform=platform, exc_info=True)
                self._awake[platform].set()
                await self._sleep(self.RETRY_SECONDS)

    async def _advance(self, platform: Platform, announcement: UUID) -> None:
        route = self._platforms[platform]
        try:
            hold = await route.pace.hold()
        except SessionLostError:
            await self._stop(announcement, StopReason.SESSION_LOST)
            return
        if hold:
            # Asked again after it: the announcement may have been stopped meanwhile.
            await self._sleep(hold)
            return
        delivery = await self._deliveries.claim(platform, self._new_id())
        if delivery is None:
            return
        await self._deliver(platform, route.to_group, delivery)
        await self._sleep(route.pace.pause())

    async def _deliver(
        self, platform: Platform, sender: AnnouncementSender, delivery: Delivery
    ) -> None:
        message_id, error = delivery.message_id, None
        status = DeliveryStatus.SENT
        try:
            async with asyncio.timeout(self.SEND_SECONDS):
                message_id = await sender(delivery.chat, delivery.text, message_id)
        except TimeoutError:
            status, error = DeliveryStatus.UNKNOWN, TimeoutError.__name__
        except Exception as failure:
            status, error = DeliveryStatus.FAILED, type(failure).__name__
            logger.warning('announcement_not_delivered', platform=platform, exc_info=True)
        await self._deliveries.finish(delivery, status, message_id=message_id, error=error)
        sent = status is DeliveryStatus.SENT
        self._failures[platform] = 0 if sent else self._failures[platform] + 1
        if self._failures[platform] >= self.MAX_FAILURES:
            self._failures[platform] = 0
            await self._stop(delivery.announcement_id, StopReason.FAILURES)

    async def _stop(self, announcement: UUID, reason: StopReason) -> None:
        await self._announcements.stop(self.ACTOR, announcement, reason)
        logger.warning('announcement_stopped', reason=reason)

    @classmethod
    def _new_id(cls) -> str:
        return cls._ID_PREFIX + secrets.token_hex(cls._ID_BYTES).upper()
