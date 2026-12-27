from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Self
from uuid import UUID

from bot.domain.models.command.config import Platform


class PersonRefusedError(Exception):
    """Raised when it is the person who doesn't take messages, not the platform that failed."""


class AnnouncementStatus(StrEnum):
    DRAFT = 'draft'
    SCHEDULED = 'scheduled'
    SENDING = 'sending'
    STOPPED = 'stopped'
    DONE = 'done'
    # Being deleted for everyone.
    RETRACTING = 'retracting'
    RETRACTED = 'retracted'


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
    RETRACTED = 'retracted'
    # The platform didn't let the bot delete it.
    KEPT = 'kept'


class AttachmentKind(StrEnum):
    IMAGE = 'image'
    VIDEO = 'video'
    AUDIO = 'audio'
    DOCUMENT = 'document'


class StopReason(StrEnum):
    PERSON = 'person'
    SESSION_LOST = 'session_lost'
    FAILURES = 'failures'


# What every platform plays or shows in the chat. Anything else goes as a file.
ATTACHMENT_KINDS: frozendict[str, AttachmentKind] = frozendict(
    {
        'image/jpeg': AttachmentKind.IMAGE,
        'image/png': AttachmentKind.IMAGE,
        'video/mp4': AttachmentKind.VIDEO,
        'audio/mpeg': AttachmentKind.AUDIO,
        'audio/mp4': AttachmentKind.AUDIO,
    }
)


@dataclass(frozen=True)
class Announcement:
    id: UUID
    text: str
    platforms: tuple[Platform, ...]
    status: AnnouncementStatus = AnnouncementStatus.DRAFT
    stop_reason: StopReason | None = None
    created_at: datetime | None = None
    scheduled_for: datetime | None = None
    # The attachment's file name.
    attachment: str | None = None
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
    is_person: bool = False


@dataclass(frozen=True)
class Attachment:
    kind: AttachmentKind
    filename: str
    mimetype: str
    data: bytes = field(repr=False)

    @classmethod
    def of(cls, filename: str, mimetype: str, data: bytes) -> Self:
        kind = ATTACHMENT_KINDS.get(mimetype, AttachmentKind.DOCUMENT)
        return cls(kind, filename, mimetype, data)


@dataclass(frozen=True)
class Notice:
    """What a platform is given to send."""

    text: str
    message_id: str
    attachment: Attachment | None = None
