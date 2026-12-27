from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from typing import ClassVar, Self
from uuid import UUID
from zoneinfo import ZoneInfo

from bot.domain.services.anonymizer import anonymize


class CurationSource(StrEnum):
    SUGGESTION = 'suggestion'
    DENIED = 'denied'
    LOW_CONFIDENCE = 'low_confidence'


@dataclass(frozen=True)
class CurationItem:
    """A request and the command it may mean, waiting for the owner."""

    TIMEZONE: ClassVar[ZoneInfo] = ZoneInfo('America/Sao_Paulo')

    id: UUID
    source: CurationSource
    text: str
    command: str
    confidence: float | None
    day: date

    @classmethod
    def of_today(
        cls, item_id: UUID, source: CurationSource, pair: tuple[str, str], confidence: float | None
    ) -> Self:
        text, command = map(anonymize, pair)
        return cls(item_id, source, text, command, confidence, cls.today())

    @classmethod
    def today(cls) -> date:
        return datetime.now(cls.TIMEZONE).date()
