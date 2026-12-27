import secrets
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from bot.application.announcements.announcement_pace import Pace
from bot.domain.models.chats.announcement import Notice

# Sends to a chat and tells the message's id. A TimeoutError says it may have arrived, and
# any other error that it surely didn't.
type AnnouncementSender = Callable[[str, Notice], Awaitable[str]]
type AnnouncementRetractor = Callable[[str, str], Awaitable[None]]


@dataclass(frozen=True)
class AnnouncementRoute:
    """How announcements leave on one platform."""

    to_group: AnnouncementSender
    to_person: AnnouncementSender
    retract: AnnouncementRetractor
    pace: Pace


def new_message_id() -> str:
    """An id that looks like WhatsApp Web's own."""
    return '3EB0' + secrets.token_hex(9).upper()
