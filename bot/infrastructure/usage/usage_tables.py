from datetime import date
from uuid import UUID

from sqlalchemy import Date, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from bot.infrastructure.database.models import Base


class CommandUsageRow(Base):
    __tablename__ = 'command_usage_daily'
    __table_args__ = (
        UniqueConstraint('chat_id', 'command_name', 'day', name='uq_usage_chat_command_day'),
    )

    chat_id: Mapped[UUID] = mapped_column(ForeignKey('chat.id', ondelete='CASCADE'))
    command_name: Mapped[str] = mapped_column(String(64))
    day: Mapped[date] = mapped_column(Date)
    count: Mapped[int] = mapped_column(Integer)
