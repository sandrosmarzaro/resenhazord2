import random
from collections.abc import Awaitable, Callable
from datetime import datetime, time, timedelta
from typing import ClassVar, Protocol
from zoneinfo import ZoneInfo

from bot.domain.models.chats.link_state import LinkState, LinkStatus


class SessionLostError(Exception):
    """Raised when WhatsApp has to be paired again before anything can be sent."""


class Pace(Protocol):
    """How fast one platform takes announcements."""

    async def hold(self) -> float:
        """The seconds until the next one may leave, or zero."""
        ...

    def pause(self) -> float:
        """The seconds to rest after each one."""
        ...


class SteadyPace:
    """For Discord and Telegram, which say themselves when it is too fast."""

    PAUSE_SECONDS: ClassVar[float] = 1.0

    async def hold(self) -> float:
        return 0.0

    def pause(self) -> float:
        return self.PAUSE_SECONDS


class WhatsAppPace:
    """Slow and uneven, since WhatsApp bans numbers that send in bulk."""

    TIMEZONE: ClassVar[ZoneInfo] = ZoneInfo('America/Sao_Paulo')
    OPENS: ClassVar[time] = time(9)
    CLOSES: ClassVar[time] = time(21)
    A_DAY: ClassVar[int] = 100
    PAUSE_SECONDS: ClassVar[tuple[float, float]] = (15.0, 45.0)
    _BROKEN: ClassVar[frozenset[LinkStatus]] = frozenset({LinkStatus.LOST, LinkStatus.PAIRING})

    def __init__(
        self,
        tried_since: Callable[[datetime], Awaitable[int]],
        link: Callable[[], Awaitable[LinkState]] | None,
        now: Callable[[ZoneInfo], datetime] = datetime.now,
    ) -> None:
        self._tried_since = tried_since
        self._link = link
        self._now = now

    async def hold(self) -> float:
        now = self._now(self.TIMEZONE)
        opens = datetime.combine(now, self.OPENS, self.TIMEZONE)
        if now < opens:
            return (opens - now).total_seconds()
        midnight = datetime.combine(now, time.min, self.TIMEZONE)
        if now.time() >= self.CLOSES or await self._tried_since(midnight) >= self.A_DAY:
            return (opens + timedelta(days=1) - now).total_seconds()
        if self._link and (await self._link()).status in self._BROKEN:
            raise SessionLostError
        return 0.0

    def pause(self) -> float:
        return random.uniform(*self.PAUSE_SECONDS)
