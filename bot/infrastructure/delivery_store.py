from datetime import datetime
from typing import ClassVar
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bot.domain.models.announcement import (
    AnnouncementStatus,
    Attachment,
    AttachmentKind,
    Delivery,
    DeliveryStatus,
)
from bot.domain.models.command.config import Platform
from bot.infrastructure.announcement_tables import AnnouncementRow, AttachmentRow, DeliveryRow
from bot.infrastructure.audience_store import SqlAudienceStore
from bot.infrastructure.config_tables import ChatRow
from bot.infrastructure.database import Database
from bot.infrastructure.subscriber_store import SqlSubscriberStore


class SqlDeliveryStore:
    """What is left to send. The rows are the queue (ADR 0019)."""

    # By the announcement's state: the deliveries still open, and what it becomes without any.
    _ENDINGS: ClassVar[
        frozendict[str, tuple[tuple[DeliveryStatus, ...], AnnouncementStatus | None]]
    ] = frozendict(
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

    def __init__(self, subscribers: SqlSubscriberStore | None = None) -> None:
        self._subscribers = subscribers

    async def next_announcement(self, platform: Platform) -> UUID | None:
        """The oldest announcement being sent with a chat still waiting on this platform."""
        async with Database.session() as session:
            return await session.scalar(
                self._waiting(platform).with_only_columns(DeliveryRow.announcement_id)
            )

    async def claim(self, platform: Platform, message_id: str) -> Delivery | None:
        """Take the next chat, saved as being sent before anything leaves.

        A chat that turned announcements off since then is skipped.
        """
        async with Database.session() as session:
            while row := await session.scalar(
                self._waiting(platform).with_for_update(of=DeliveryRow)
            ):
                chat = await session.scalar(
                    select(ChatRow.native_id).where(
                        ChatRow.id == row.target,
                        SqlAudienceStore.is_present(),
                        SqlAudienceStore.takes_announcements(),
                    )
                )
                is_person = chat is None
                if is_person:
                    chat = await self._person(session, row)
                if chat is None:
                    row.status = DeliveryStatus.SKIPPED
                    await self.complete(session, row.announcement_id)
                    continue
                row.status = DeliveryStatus.SENDING
                # A second try keeps the id, so WhatsApp shows the message once.
                kept_id = row.message_id = row.message_id or message_id
                row.sent_at = func.now()
                announcement = await session.get_one(AnnouncementRow, row.announcement_id)
                delivery = Delivery(
                    row.id, announcement.id, chat, announcement.text, kept_id, is_person
                )
                await session.commit()
                return delivery
            await session.commit()
            return None

    async def next_retraction(self, platform: Platform) -> Delivery | None:
        """A message to delete. Deleting twice does no harm, so nothing is saved before it."""
        query = (
            select(DeliveryRow, ChatRow.native_id)
            .join(AnnouncementRow, AnnouncementRow.id == DeliveryRow.announcement_id)
            .outerjoin(ChatRow, ChatRow.id == DeliveryRow.target)
            .where(
                DeliveryRow.platform == platform,
                DeliveryRow.status.in_([DeliveryStatus.SENT, DeliveryStatus.UNKNOWN]),
                AnnouncementRow.status == AnnouncementStatus.RETRACTING,
            )
            .order_by(DeliveryRow.id)
            .limit(1)
        )
        async with Database.session() as session:
            while found := (await session.execute(query)).first():
                row, chat = found
                if chat := chat or await self._person(session, row):
                    await session.commit()
                    return Delivery(row.id, row.announcement_id, chat, '', row.message_id or '')
                # They left the list, and their contact went with it.
                row.status = DeliveryStatus.KEPT
                await self.complete(session, row.announcement_id)
            await session.commit()
            return None

    async def _person(self, session: AsyncSession, row: DeliveryRow) -> str | None:
        if self._subscribers is None:
            return None
        return await self._subscribers.address(session, Platform(row.platform), row.target)

    async def attachment(self, announcement_id: UUID) -> Attachment | None:
        query = select(AttachmentRow).where(AttachmentRow.announcement_id == announcement_id)
        async with Database.session() as session:
            row = await session.scalar(query)
            if row is None:
                return None
            return Attachment(AttachmentKind(row.kind), row.filename, row.mimetype, row.data or b'')

    async def finish(
        self, delivery: Delivery, status: DeliveryStatus, *, message_id: str, error: str | None
    ) -> None:
        async with Database.session() as session:
            await session.execute(
                update(DeliveryRow)
                .where(DeliveryRow.id == delivery.id)
                .values(status=status, message_id=message_id, error=error)
            )
            await self.complete(session, delivery.announcement_id)
            await session.commit()

    async def recover(self, platform: Platform) -> None:
        """Nobody knows whether what a crash interrupted was sent, so it isn't sent again."""
        async with Database.session() as session:
            interrupted = await session.scalars(
                update(DeliveryRow)
                .where(
                    DeliveryRow.platform == platform,
                    DeliveryRow.status == DeliveryStatus.SENDING,
                )
                .values(status=DeliveryStatus.UNKNOWN)
                .returning(DeliveryRow.announcement_id)
            )
            for announcement_id in set(interrupted):
                await self.complete(session, announcement_id)
            await session.commit()

    async def tried_since(self, platform: Platform, moment: datetime) -> int:
        query = select(func.count()).where(
            DeliveryRow.platform == platform, DeliveryRow.sent_at >= moment
        )
        async with Database.session() as session:
            return await session.scalar(query) or 0

    @staticmethod
    def _waiting(platform: Platform):
        return (
            select(DeliveryRow)
            .join(AnnouncementRow, AnnouncementRow.id == DeliveryRow.announcement_id)
            .where(
                DeliveryRow.platform == platform,
                DeliveryRow.status == DeliveryStatus.WAITING,
                AnnouncementRow.status == AnnouncementStatus.SENDING,
            )
            .order_by(DeliveryRow.announcement_id, DeliveryRow.id)
            .limit(1)
        )

    @classmethod
    async def complete(cls, session: AsyncSession, announcement_id: UUID) -> None:
        """Close the announcement after its last chat."""
        # Locked, or two platforms ending together would each see the other's still open.
        row = await session.get_one(AnnouncementRow, announcement_id, with_for_update=True)
        open_states, closed = cls._ENDINGS.get(row.status, ((), None))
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
