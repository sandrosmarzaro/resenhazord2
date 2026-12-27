import calendar
from dataclasses import dataclass
from datetime import date
from zoneinfo import ZoneInfo

# The groups are Brazilian, so the day turns at midnight in Brasília.
BIRTHDAY_TIMEZONE = ZoneInfo('America/Sao_Paulo')
_LEAP_DAY = (29, 2)
_LAST_DAY_OF_FEBRUARY = (28, 2)


@dataclass(frozen=True)
class Birthday:
    user_jid: str
    day: int
    month: int


def dates_celebrated(today: date) -> list[tuple[int, int]]:
    """The (day, month) pairs of today. Without a February 29, it moves to the 28th."""
    dates = [(today.day, today.month)]
    if dates[0] == _LAST_DAY_OF_FEBRUARY and not calendar.isleap(today.year):
        dates.append(_LEAP_DAY)
    return dates
