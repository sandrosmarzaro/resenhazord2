from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from itertools import batched
from typing import ClassVar

from sqlalchemy import ColumnElement, Integer, cast, extract, func, select
from sqlalchemy.dialects.postgresql import Insert, insert

from bot.domain.constants import BR_TIMEZONE
from bot.domain.models.usage.moment import Moment
from bot.domain.models.usage.traffic import Tally
from bot.domain.models.usage.usage_map import HourTally, UsageMap
from bot.infrastructure.database.database import database_session
from bot.infrastructure.usage.moment_tables import CommandMomentRow


@dataclass(frozen=True)
class MomentFilter:
    since: datetime
    platform: str | None = None
    country: str | None = None


class SqlMomentStore:
    # A statement takes 32767 values, and a row has ten.
    BATCH: ClassVar[int] = 1000

    async def save(self, moments: Sequence[Moment]) -> None:
        """Set the hours' totals. Saving the same ones twice changes nothing."""
        async with database_session() as session:
            for batch in batched(moments, self.BATCH, strict=False):
                await session.execute(self._upsert(batch))
            await session.commit()

    @staticmethod
    def _upsert(moments: Sequence[Moment]) -> Insert:
        statement = insert(CommandMomentRow).values(
            [
                {
                    'hour': moment.hour,
                    'platform': moment.platform,
                    'command_name': moment.command,
                    'country': moment.origin.country,
                    'timezone': moment.origin.timezone,
                    'runs': moment.runs,
                    'failures': moment.failures,
                }
                for moment in moments
            ]
        )
        # The greatest: a Redis that lost its data counts the hour again from zero.
        greatest = {
            name: func.greatest(CommandMomentRow.__table__.c[name], statement.excluded[name])
            for name in ('runs', 'failures')
        }
        return statement.on_conflict_do_update(
            constraint='uq_command_moment', set_={**greatest, 'updated_at': func.now()}
        )

    async def map(self, wanted: MomentFilter) -> UsageMap:
        total = func.sum(CommandMomentRow.runs)
        hour = cast(
            extract('hour', func.timezone(BR_TIMEZONE.key, CommandMomentRow.hour)), Integer
        ).label('hour_of_day')
        among = self._among(wanted)
        of_country = (
            [*among, CommandMomentRow.country == wanted.country]
            if wanted.country is not None
            else among
        )
        hours = (
            select(CommandMomentRow.command_name, hour, total)
            .where(*of_country)
            .group_by(CommandMomentRow.command_name, hour)
            .order_by(CommandMomentRow.command_name, hour)
        )
        countries = (
            select(CommandMomentRow.country, total)
            .where(*among)
            .group_by(CommandMomentRow.country)
            .order_by(total.desc(), CommandMomentRow.country)
        )
        async with database_session() as session:
            by_hour = await session.execute(hours)
            by_country = await session.execute(countries)
            return UsageMap(
                hours=[
                    HourTally(command=name, hour=at, count=count) for name, at, count in by_hour
                ],
                countries=[Tally(name=name, count=count) for name, count in by_country],
            )

    async def ranking(self, since: datetime) -> list[Tally]:
        """How many times each command worked, on every platform, the most used first."""
        worked = func.sum(CommandMomentRow.runs - CommandMomentRow.failures)
        query = (
            select(CommandMomentRow.command_name, worked)
            .where(CommandMomentRow.hour >= since)
            .group_by(CommandMomentRow.command_name)
            .having(worked > 0)
            .order_by(worked.desc(), CommandMomentRow.command_name)
        )
        async with database_session() as session:
            return [Tally(name=name, count=count) for name, count in await session.execute(query)]

    @staticmethod
    def _among(wanted: MomentFilter) -> list[ColumnElement[bool]]:
        since = CommandMomentRow.hour >= wanted.since
        if wanted.platform is None:
            return [since]
        return [since, CommandMomentRow.platform == wanted.platform]
