from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from bot.domain.models.chats.announcement import (
    AnnouncementStatus,
    AttachmentKind,
    DeliveryStatus,
    StopReason,
)
from bot.domain.models.command.config import Platform
from bot.infrastructure.database.models import Base


class AnnouncementRow(Base):
    __tablename__ = 'announcement'

    text: Mapped[str] = mapped_column(Text)
    audience: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[AnnouncementStatus] = mapped_column(String(16))
    stop_reason: Mapped[StopReason | None] = mapped_column(String(16))
    created_by: Mapped[str] = mapped_column(Text)
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AttachmentRow(Base):
    __tablename__ = 'announcement_attachment'

    announcement_id: Mapped[UUID] = mapped_column(
        ForeignKey('announcement.id', ondelete='CASCADE'), unique=True
    )
    kind: Mapped[AttachmentKind] = mapped_column(String(16))
    filename: Mapped[str] = mapped_column(Text)
    mimetype: Mapped[str] = mapped_column(Text)
    # Dropped once every chat got it.
    data: Mapped[bytes | None] = mapped_column(LargeBinary)


class DeliveryRow(Base):
    __tablename__ = 'announcement_delivery'
    __table_args__ = (
        UniqueConstraint('announcement_id', 'target', name='uq_delivery_announcement_target'),
        Index('ix_delivery_platform_status', 'platform', 'status'),
    )

    announcement_id: Mapped[UUID] = mapped_column(ForeignKey('announcement.id', ondelete='CASCADE'))
    # The id here of a chat or a subscriber, never the platform's.
    target: Mapped[UUID] = mapped_column()
    platform: Mapped[Platform] = mapped_column(String(16))
    status: Mapped[DeliveryStatus] = mapped_column(String(16))
    message_id: Mapped[str | None] = mapped_column(String(64))
    # When it was last tried, whatever came out of it.
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(String(64))


class SubscriberRow(Base):
    __tablename__ = 'subscriber'
    __table_args__ = (
        UniqueConstraint('platform', 'contact_hash', name='uq_subscriber_platform_contact'),
    )

    platform: Mapped[Platform] = mapped_column(String(16))
    # Finds the person again without reading the contact.
    contact_hash: Mapped[str] = mapped_column(String(64))
    contact_encrypted: Mapped[str] = mapped_column(Text)
