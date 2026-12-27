from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class Change:
    """What someone did in the bot's administration."""

    actor: str
    action: str
    target: str
    # None before it existed, and after it is gone.
    before: dict[str, Any] | None
    after: dict[str, Any] | None


@dataclass(frozen=True)
class AuditEntry:
    change: Change
    at: datetime
