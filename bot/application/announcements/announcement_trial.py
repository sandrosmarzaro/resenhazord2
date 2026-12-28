import asyncio

import structlog

from bot.application.announcements.announcement_route import AnnouncementSender, new_message_id
from bot.application.announcements.announcer import Announcer
from bot.domain.models.chats.announcement import Announcement, Notice
from bot.domain.models.command.config import Platform
from bot.ports.storage.announcement_ports import AttachmentStore

logger = structlog.get_logger()


class NotShownError(Exception):
    """Raised when the platform didn't take the test message."""


class AnnouncementTrial:
    def __init__(self, attachments: AttachmentStore) -> None:
        self._attachments = attachments
        self._senders: dict[Platform, AnnouncementSender] = {}

    def register(self, platform: Platform, to_person: AnnouncementSender) -> None:
        self._senders[platform] = to_person

    async def send(self, platform: Platform, person: str, announcement: Announcement) -> None:
        """Show the message to one person, outside the pace and the count of the day."""
        try:
            attachment = await self._attachments.of(announcement.id)
            async with asyncio.timeout(Announcer.SEND_SECONDS):
                await self._senders[platform](
                    person, Notice(announcement.text, new_message_id(), attachment)
                )
        except Exception as error:
            logger.warning('announcement_test_failed', platform=platform, exc_info=True)
            raise NotShownError from error
