from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.domain.models.chats.announcement import (
    Announcement,
    AnnouncementStatus,
    DeliveryStatus,
    StopReason,
)
from bot.domain.models.command.config import Platform
from bot.infrastructure.announcements.announcement_tables import (
    AnnouncementRow,
    AttachmentRow,
    DeliveryRow,
)


async def read_announcements(
    session: AsyncSession, rows: Sequence[AnnouncementRow]
) -> list[Announcement]:
    counts: dict[UUID, dict[DeliveryStatus, int]] = {row.id: {} for row in rows}
    query = (
        select(DeliveryRow.announcement_id, DeliveryRow.status, func.count())
        .where(DeliveryRow.announcement_id.in_(counts))
        .group_by(DeliveryRow.announcement_id, DeliveryRow.status)
    )
    for announcement_id, status, count in await session.execute(query):
        counts[announcement_id][DeliveryStatus(status)] = count
    files = await _attachments(session, list(counts))
    return [_announcement(row, counts[row.id], files.get(row.id)) for row in rows]


async def _attachments(session: AsyncSession, ids: Sequence[UUID]) -> dict[UUID, str]:
    query = select(AttachmentRow.announcement_id, AttachmentRow.filename).where(
        AttachmentRow.announcement_id.in_(ids)
    )
    return dict((await session.execute(query)).tuples().all())


def _announcement(
    row: AnnouncementRow, deliveries: dict[DeliveryStatus, int], attachment: str | None
) -> Announcement:
    return Announcement(
        id=row.id,
        text=row.text,
        platforms=tuple(map(Platform, row.audience['platforms'])),
        status=AnnouncementStatus(row.status),
        stop_reason=StopReason(row.stop_reason) if row.stop_reason else None,
        created_at=row.created_at,
        scheduled_for=row.scheduled_for,
        attachment=attachment,
        deliveries=deliveries,
    )
