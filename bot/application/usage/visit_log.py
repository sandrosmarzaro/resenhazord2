import asyncio
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import ClassVar

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

from bot.data.telemetry.usage_fields import FIELD_SEPARATOR
from bot.domain.models.usage.moment import Visit, VisitOutcome
from bot.domain.services.visitor import visitor_of
from bot.infrastructure.usage.pending_tally import PendingTally
from bot.infrastructure.usage.visit_store import SqlVisitStore

logger = structlog.get_logger()


class VisitLog:
    """What each visitor asks of the chat on the home, to find who abuses it (ADR 0020)."""

    KEPT_DAYS: ClassVar[int] = 90

    def __init__(self, redis: Redis, store: SqlVisitStore) -> None:
        self._store = store
        self._pending = PendingTally(redis, 'visits')
        # The loop keeps only a weak reference to a task.
        self._writing: set[asyncio.Task[None]] = set()

    def record(self, address: str, command: str, outcome: VisitOutcome) -> None:
        """Count in the background, so the visitor never waits for a statistic."""
        field = FIELD_SEPARATOR.join((visitor_of(address), command, outcome))
        task = asyncio.create_task(self._count(field))
        self._writing.add(task)
        task.add_done_callback(self._writing.discard)

    async def copy(self) -> None:
        # First, so a copy that fails keeps no address for longer.
        await self._store.forget(before=datetime.now(UTC) - timedelta(days=self.KEPT_DAYS))
        await self._pending.copy(self._save)

    async def _count(self, field: str) -> None:
        hour = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
        try:
            await self._pending.add(hour.isoformat(), field)
        except RedisError as error:
            logger.warning('visit_not_counted', error=type(error).__name__)

    async def _save(self, hour: str, totals: Mapping[str, int]) -> None:
        visits = []
        for field, count in totals.items():
            address, command, outcome = field.split(FIELD_SEPARATOR)
            moment = datetime.fromisoformat(hour)
            visits.append(Visit(moment, address, command, VisitOutcome(outcome), count))
        await self._store.save(visits)
