from collections.abc import Sequence
from datetime import datetime
from itertools import batched
from typing import ClassVar

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import Insert, insert

from bot.domain.models.usage.moment import Moment
from bot.domain.models.usage.tally import Tally
from bot.infrastructure.database.database import database_session
from bot.infrastructure.usage.moment_tables import CommandMomentRow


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
