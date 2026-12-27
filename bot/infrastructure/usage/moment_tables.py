from datetime import datetime

from sqlalchemy import DateTime, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from bot.infrastructure.database.models import Base


class CommandMomentRow(Base):
    __tablename__ = 'command_moment'
    __table_args__ = (
        UniqueConstraint(
            'hour', 'platform', 'command_name', 'country', 'timezone', name='uq_command_moment'
        ),
    )

    hour: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    platform: Mapped[str] = mapped_column(String(16))
    command_name: Mapped[str] = mapped_column(String(64))
    # Empty when unknown: in a unique constraint no null equals another.
    country: Mapped[str] = mapped_column(String(3))
    timezone: Mapped[str] = mapped_column(String(64))
    runs: Mapped[int] = mapped_column(Integer)
    failures: Mapped[int] = mapped_column(Integer)


class ChatVisitRow(Base):
    __tablename__ = 'chat_visit'
    __table_args__ = (
        UniqueConstraint('hour', 'address', 'command_name', 'outcome', name='uq_chat_visit'),
    )

    hour: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # An IPv6 one has up to 39 characters, and 45 with an IPv4 inside.
    address: Mapped[str] = mapped_column(String(45))
    command_name: Mapped[str] = mapped_column(String(64))
    outcome: Mapped[str] = mapped_column(String(16))
    count: Mapped[int] = mapped_column(Integer)
