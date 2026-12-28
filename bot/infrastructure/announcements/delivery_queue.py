from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.domain.models.chats.announcement import (
    AnnouncementStatus,
    Delivery,
    DeliveryStatus,
)
from bot.domain.models.command.config import Platform
from bot.infrastructure.announcements.announcement_closing import close_when_done
from bot.infrastructure.announcements.announcement_tables import (
    AnnouncementRow,
    DeliveryRow,
)
from bot.infrastructure.announcements.audience_store import SqlAudienceStore
from bot.infrastructure.announcements.subscriber_store import SqlSubscriberContacts
from bot.infrastructure.database.config_tables import ChatRow
from bot.infrastructure.database.database import database_session


class SqlDeliveryQueue:
    """What is left to send. The rows are the queue (ADR 0019)."""

    def __init__(self, subscribers: SqlSubscriberContacts | None = None) -> None:
        self._subscribers = subscribers

    async def next_announcement(self, platform: Platform) -> UUID | None:
        """The oldest announcement being sent with a chat still waiting on this platform."""
        async with database_session() as session:
            return await session.scalar(
                self._waiting(platform).with_only_columns(DeliveryRow.announcement_id)
            )

    async def claim(self, platform: Platform, message_id: str) -> Delivery | None:
        """Take the next chat, saved as being sent before anything leaves.

        A chat that turned announcements off since then is skipped.
        """
        async with database_session() as session:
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
                    await close_when_done(session, row.announcement_id)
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
        async with database_session() as session:
            while found := (await session.execute(query)).first():
                row, chat = found
                if chat := chat or await self._person(session, row):
                    await session.commit()
                    return Delivery(row.id, row.announcement_id, chat, '', row.message_id or '')
                # They left the list, and their contact went with it.
                row.status = DeliveryStatus.KEPT
                await close_when_done(session, row.announcement_id)
            await session.commit()
            return None

    async def _person(self, session: AsyncSession, row: DeliveryRow) -> str | None:
        if self._subscribers is None:
            return None
        return await self._subscribers.address(session, Platform(row.platform), row.target)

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
