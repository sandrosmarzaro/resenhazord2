import asyncio
from collections import Counter
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import ClassVar

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

from bot.application.usage.origins import Origins
from bot.data.bot.config_defaults import TOGGLABLE_SCOPES
from bot.data.telemetry.usage_fields import FIELD_SEPARATOR
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import CommandConfig, Platform
from bot.domain.models.usage.moment import Moment, Origin
from bot.infrastructure.usage.moment_store import SqlMomentStore
from bot.infrastructure.usage.pending_tally import PendingTally

logger = structlog.get_logger()


class MomentLog:
    """Counts at what hour and in what place each command runs. It names nobody."""

    # A redelivery (ADR 0001) follows a crash within minutes; a day covers a long outage too.
    SEEN_SECONDS: ClassVar[int] = 86_400
    _RUN: ClassVar[str] = 'run'
    _FAILURE: ClassVar[str] = 'failure'

    def __init__(self, redis: Redis, store: SqlMomentStore, origins: Origins) -> None:
        self._redis = redis
        self._store = store
        self._origins = origins
        self._pending = PendingTally(redis, 'moments')
        # The loop keeps only a weak reference to a task.
        self._counting: set[asyncio.Task[None]] = set()

    def record(
        self, config: CommandConfig, data: CommandData, failure: BaseException | None
    ) -> None:
        """Count in the background, so the reply never waits for a statistic."""
        if config.scope not in TOGGLABLE_SCOPES:
            return
        ending = self._FAILURE if failure else self._RUN
        hour = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
        task = asyncio.create_task(self._count(hour, config.name, data, ending))
        self._counting.add(task)
        task.add_done_callback(self._counting.discard)

    async def copy(self) -> None:
        await self._pending.copy(self._save)

    async def _count(self, hour: datetime, command: str, data: CommandData, ending: str) -> None:
        platform = data.platform or Platform.WHATSAPP
        try:
            if not await self._is_first(f'{platform}:{data.jid}', data, f'{command}:{ending}'):
                return
            origin = await self._origins.of(data)
            fields = (platform, command, origin.country, origin.timezone, ending)
            await self._pending.add(hour.isoformat(), FIELD_SEPARATOR.join(fields))
        except RedisError as error:
            logger.warning('moment_not_counted', error=type(error).__name__)

    async def _is_first(self, chat: str, data: CommandData, what: str) -> bool:
        if not data.message_id:
            return True
        key = f'moment_seen:{chat}:{data.message_id}:{what}'
        return bool(await self._redis.set(key, 1, nx=True, ex=self.SEEN_SECONDS))

    async def _save(self, hour: str, totals: Mapping[str, int]) -> None:
        endings: dict[tuple[str, ...], Counter[str]] = {}
        for field, count in totals.items():
            *place, ending = field.split(FIELD_SEPARATOR)
            endings.setdefault(tuple(place), Counter())[ending] = count
        await self._store.save(
            [
                Moment(
                    datetime.fromisoformat(hour),
                    platform,
                    command,
                    Origin(country, timezone),
                    runs=counts.total(),
                    failures=counts[self._FAILURE],
                )
                for (platform, command, country, timezone), counts in endings.items()
            ]
        )
