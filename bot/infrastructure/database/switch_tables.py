from typing import Any

from sqlalchemy import Boolean, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from bot.domain.models.command.config import Platform
from bot.domain.models.people.global_block import BlockKind
from bot.infrastructure.database.models import Base


class FlagRow(Base):
    __tablename__ = 'flag'
    __table_args__ = (UniqueConstraint('name', 'platform', name='uq_flag_name_platform'),)

    name: Mapped[str] = mapped_column(String(64))
    platform: Mapped[Platform] = mapped_column(String(16))
    enabled: Mapped[bool] = mapped_column(Boolean)
    reason: Mapped[str] = mapped_column(Text)


class MaintenanceRow(Base):
    __tablename__ = 'maintenance'

    enabled: Mapped[bool] = mapped_column(Boolean)
    message: Mapped[str] = mapped_column(Text)


class GlobalBlockRow(Base):
    __tablename__ = 'global_block'
    __table_args__ = (
        UniqueConstraint('platform', 'native_id', name='uq_global_block_platform_native'),
    )

    platform: Mapped[Platform] = mapped_column(String(16))
    kind: Mapped[BlockKind] = mapped_column(String(8))
    native_id: Mapped[str] = mapped_column(String(64))
    alt_id: Mapped[str | None] = mapped_column(String(64))


class AuditEntryRow(Base):
    __tablename__ = 'audit_entry'

    actor: Mapped[str] = mapped_column(Text)
    action: Mapped[str] = mapped_column(String(64))
    target: Mapped[str] = mapped_column(Text)
    # None before it existed, and after it is gone.
    before: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    after: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
