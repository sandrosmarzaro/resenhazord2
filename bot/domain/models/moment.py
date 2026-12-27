from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


@dataclass(frozen=True)
class Origin:
    """Where a command came from. Empty when the platform doesn't say."""

    country: str = ''
    timezone: str = ''


@dataclass(frozen=True)
class Moment:
    """How a command did in one hour, among the people of one place."""

    hour: datetime
    platform: str
    command: str
    origin: Origin
    runs: int
    failures: int


class VisitOutcome(StrEnum):
    REPLY = 'reply'
    GROUP_ONLY = 'group_only'
    UNKNOWN = 'unknown'
    OFF = 'off'
    # Over the limit. What was asked isn't read, so there is no command.
    REFUSED = 'refused'


@dataclass(frozen=True)
class Visit:
    """How many times one visitor of the home asked for a command in an hour."""

    hour: datetime
    address: str
    command: str
    outcome: VisitOutcome
    count: int
