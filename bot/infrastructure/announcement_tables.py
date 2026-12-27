from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from bot.domain.commands.base import Platform
from bot.domain.models.announcement import AnnouncementStatus, DeliveryStatus, StopReason
from bot.infrastructure.models import Base


class AnnouncementRow(Base):
    __tablename__ = 'announcement'

    text: Mapped[str] = mapped_column(Text)
    audience: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[AnnouncementStatus] = mapped_column(String(16))
    stop_reason: Mapped[StopReason | None] = mapped_column(String(16))
    created_by: Mapped[str] = mapped_column(Text)


class DeliveryRow(Base):
    __tablename__ = 'announcement_delivery'
    __table_args__ = (
        UniqueConstraint('announcement_id', 'target', name='uq_delivery_announcement_target'),
        Index('ix_delivery_platform_status', 'platform', 'status'),
    )

    announcement_id: Mapped[UUID] = mapped_column(ForeignKey('announcement.id', ondelete='CASCADE'))
    # The chat's id here, never the platform's.
    target: Mapped[UUID] = mapped_column()
    platform: Mapped[Platform] = mapped_column(String(16))
    status: Mapped[DeliveryStatus] = mapped_column(String(16))
    message_id: Mapped[str | None] = mapped_column(String(64))
    # When it was last tried, whatever came out of it.
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(String(64))
