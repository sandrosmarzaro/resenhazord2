from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from bot.domain.models.chats.announcement import (
    Announcement,
    Attachment,
    Delivery,
    DeliveryStatus,
    StopReason,
    Target,
)
from bot.domain.models.command.config import Platform


class AnnouncementReader(Protocol):
    async def latest(self) -> list[Announcement]: ...

    async def find(self, announcement_id: UUID) -> Announcement | None: ...

    async def scheduled(self) -> list[Announcement]: ...


class DraftStore(Protocol):
    async def write(self, actor: str, draft: Announcement) -> bool: ...

    async def delete(self, actor: str, announcement_id: UUID) -> bool: ...


class AttachmentStore(Protocol):
    async def replace(
        self, actor: str, announcement_id: UUID, attachment: Attachment | None
    ) -> bool: ...

    async def of(self, announcement_id: UUID) -> Attachment | None: ...


class AnnouncementStarts(Protocol):
    async def send(
        self, actor: str, announcement: Announcement, targets: Sequence[Target]
    ) -> bool: ...

    async def resume(self, actor: str, announcement_id: UUID) -> bool: ...

    async def schedule(
        self,
        actor: str,
        announcement_id: UUID,
        moment: datetime | None,
        *,
        was: datetime | None = None,
    ) -> bool: ...


class AnnouncementEnds(Protocol):
    async def stop(self, actor: str, announcement_id: UUID, reason: StopReason) -> bool: ...

    async def retract(self, actor: str, announcement_id: UUID) -> bool: ...


class DeliveryQueue(Protocol):
    async def next_announcement(self, platform: Platform) -> UUID | None: ...

    async def claim(self, platform: Platform, message_id: str) -> Delivery | None: ...

    async def next_retraction(self, platform: Platform) -> Delivery | None: ...


class DeliveryLog(Protocol):
    async def finish(
        self, delivery: Delivery, status: DeliveryStatus, *, message_id: str, error: str | None
    ) -> None: ...

    async def recover(self, platform: Platform) -> None: ...


class GroupAudience(Protocol):
    async def groups(self, platform: Platform) -> list[tuple[Target, bool]]: ...


class PeopleAudience(Protocol):
    async def targets(self, platform: Platform) -> list[Target]: ...


@dataclass(frozen=True)
class AnnouncementStores:
    reader: AnnouncementReader
    drafts: DraftStore
    attachments: AttachmentStore
    starts: AnnouncementStarts
    ends: AnnouncementEnds


@dataclass(frozen=True)
class Deliveries:
    queue: DeliveryQueue
    log: DeliveryLog
