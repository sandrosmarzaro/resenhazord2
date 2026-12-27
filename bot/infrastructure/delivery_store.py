from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bot.domain.commands.base import Platform
from bot.domain.models.announcement import AnnouncementStatus, Delivery, DeliveryStatus
from bot.infrastructure.announcement_tables import AnnouncementRow, DeliveryRow
from bot.infrastructure.audience_store import SqlAudienceStore
from bot.infrastructure.config_tables import ChatRow
from bot.infrastructure.database import Database


class SqlDeliveryStore:
    """What is left to send. The rows are the queue (ADR 0019)."""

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
                if chat is None:
                    row.status = DeliveryStatus.SKIPPED
                    await self.complete(session, row.announcement_id)
                    continue
                row.status = DeliveryStatus.SENDING
                # A second try keeps the id, so WhatsApp shows the message once.
                kept_id = row.message_id = row.message_id or message_id
                row.sent_at = func.now()
                announcement = await session.get_one(AnnouncementRow, row.announcement_id)
                delivery = Delivery(row.id, announcement.id, chat, announcement.text, kept_id)
                await session.commit()
                return delivery
            await session.commit()
            return None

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

    @staticmethod
    async def complete(session: AsyncSession, announcement_id: UUID) -> None:
        """Close the announcement after its last chat."""
        # Locked, or two platforms ending together would each see the other's still open.
        row = await session.get_one(AnnouncementRow, announcement_id, with_for_update=True)
        await session.flush()
        left = await session.scalar(
            select(func.count()).where(
                DeliveryRow.announcement_id == announcement_id,
                DeliveryRow.status.in_([DeliveryStatus.WAITING, DeliveryStatus.SENDING]),
            )
        )
        if not left and row.status == AnnouncementStatus.SENDING:
            row.status = AnnouncementStatus.DONE
