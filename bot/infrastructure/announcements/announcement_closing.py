from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bot.domain.models.chats.announcement import AnnouncementStatus, DeliveryStatus
from bot.infrastructure.announcements.announcement_tables import (
    AnnouncementRow,
    AttachmentRow,
    DeliveryRow,
)

# The deliveries still open, and what the announcement becomes without any.
type _Ending = tuple[tuple[DeliveryStatus, ...], AnnouncementStatus | None]

_ENDINGS: frozendict[str, _Ending] = frozendict(
    {
        AnnouncementStatus.SENDING: (
            (DeliveryStatus.WAITING, DeliveryStatus.SENDING),
            AnnouncementStatus.DONE,
        ),
        AnnouncementStatus.RETRACTING: (
            # One on its way when it was stopped still has to be deleted after.
            (DeliveryStatus.SENDING, DeliveryStatus.SENT, DeliveryStatus.UNKNOWN),
            AnnouncementStatus.RETRACTED,
        ),
    }
)


async def close_when_done(session: AsyncSession, announcement_id: UUID) -> None:
    """Close the announcement after its last chat."""
    # Locked, or two platforms ending together would each see the other's still open.
    row = await session.get_one(AnnouncementRow, announcement_id, with_for_update=True)
    open_states, closed = _ENDINGS.get(row.status, ((), None))
    if closed is None:
        return
    await session.flush()
    left = await session.scalar(
        select(func.count()).where(
            DeliveryRow.announcement_id == announcement_id,
            DeliveryRow.status.in_(open_states),
        )
    )
    if left:
        return
    row.status = closed
    await session.execute(
        update(AttachmentRow)
        .where(AttachmentRow.announcement_id == announcement_id)
        .values(data=None)
    )
