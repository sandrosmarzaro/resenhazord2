from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from bot.domain.commands.base import Platform


class AnnouncementStatus(StrEnum):
    DRAFT = 'draft'
    SENDING = 'sending'
    STOPPED = 'stopped'
    DONE = 'done'


class DeliveryStatus(StrEnum):
    WAITING = 'waiting'
    # Saved before the message leaves. After a crash it becomes unknown.
    SENDING = 'sending'
    SENT = 'sent'
    FAILED = 'failed'
    # It may have arrived, so it is never sent again.
    UNKNOWN = 'unknown'
    # The chat left the audience after the announcement started.
    SKIPPED = 'skipped'


class StopReason(StrEnum):
    PERSON = 'person'
    SESSION_LOST = 'session_lost'
    FAILURES = 'failures'


@dataclass(frozen=True)
class Announcement:
    id: UUID
    text: str
    platforms: tuple[Platform, ...]
    status: AnnouncementStatus = AnnouncementStatus.DRAFT
    stop_reason: StopReason | None = None
    created_at: datetime | None = None
    # How many chats are in each state. Empty until it is sent.
    deliveries: dict[DeliveryStatus, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Target:
    """A chat an announcement goes to."""

    id: UUID
    platform: Platform
    native_id: str


@dataclass(frozen=True)
class Delivery:
    """An announcement on its way to one chat."""

    id: UUID
    announcement_id: UUID
    chat: str
    text: str
    # WhatsApp takes it from here. The others answer with their own.
    message_id: str
