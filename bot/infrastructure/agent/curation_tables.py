from datetime import date

from sqlalchemy import Date, Float, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from bot.domain.models.agent.curation_item import CurationSource
from bot.infrastructure.database.models import Base


class CurationItemRow(Base):
    __tablename__ = 'curation_item'

    source: Mapped[CurationSource] = mapped_column(String(16))
    text: Mapped[str] = mapped_column(Text)
    command: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float | None] = mapped_column(Float)
    day: Mapped[date] = mapped_column(Date, index=True)


class AgentExampleRow(Base):
    __tablename__ = 'agent_example'

    text: Mapped[str] = mapped_column(Text)
    command: Mapped[str] = mapped_column(Text)
