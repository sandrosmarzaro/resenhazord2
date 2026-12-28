from collections.abc import Awaitable, Callable, Mapping, Sequence
from datetime import date, datetime
from typing import Protocol

from bot.domain.models.chats.chat_config import ChatKey
from bot.domain.models.usage.moment import Moment, Visit
from bot.domain.models.usage.traffic import Tally, Traffic
from bot.domain.models.usage.usage import Usage


class TallyPort(Protocol):
    """Counts kept by period until they are copied to the database."""

    async def add(self, period: str, field: str) -> None: ...

    async def copy(self, save: Callable[[str, Mapping[str, int]], Awaitable[None]]) -> None: ...


class UsagePort(Protocol):
    async def save(self, day: date, usages: Sequence[Usage]) -> None: ...

    async def ranking(self, since: date, chat: ChatKey | None = None) -> list[Tally]: ...


class MomentsPort(Protocol):
    async def save(self, moments: Sequence[Moment]) -> None: ...


class VisitsPort(Protocol):
    async def save(self, visits: Sequence[Visit]) -> None: ...

    async def forget(self, before: datetime) -> None: ...


class TrafficPort(Protocol):
    async def traffic(self, days: int) -> Traffic: ...
