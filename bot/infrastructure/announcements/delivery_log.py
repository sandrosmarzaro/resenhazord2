from datetime import datetime

from sqlalchemy import func, select, update

from bot.domain.models.chats.announcement import (
    Delivery,
    DeliveryStatus,
)
from bot.domain.models.command.config import Platform
from bot.infrastructure.announcements.announcement_closing import close_when_done
from bot.infrastructure.announcements.announcement_tables import (
    DeliveryRow,
)
from bot.infrastructure.database.database import database_session


class SqlDeliveryLog:
    """What became of each delivery."""

    async def finish(
        self, delivery: Delivery, status: DeliveryStatus, *, message_id: str, error: str | None
    ) -> None:
        async with database_session() as session:
            await session.execute(
                update(DeliveryRow)
                .where(DeliveryRow.id == delivery.id)
                .values(status=status, message_id=message_id, error=error)
            )
            await close_when_done(session, delivery.announcement_id)
            await session.commit()

    async def recover(self, platform: Platform) -> None:
        """Nobody knows whether what a crash interrupted was sent, so it isn't sent again."""
        async with database_session() as session:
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
                await close_when_done(session, announcement_id)
            await session.commit()

    async def tried_since(self, platform: Platform, moment: datetime) -> int:
        query = select(func.count()).where(
            DeliveryRow.platform == platform, DeliveryRow.sent_at >= moment
        )
        async with database_session() as session:
            return await session.scalar(query) or 0
