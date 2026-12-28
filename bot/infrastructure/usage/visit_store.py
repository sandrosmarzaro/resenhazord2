from collections.abc import Sequence
from datetime import datetime
from itertools import batched
from typing import ClassVar

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import Insert, insert

from bot.domain.models.usage.moment import Visit, VisitOutcome
from bot.domain.models.usage.usage_map import Visitor
from bot.infrastructure.database.database import database_session
from bot.infrastructure.usage.moment_tables import ChatVisitRow


class SqlVisitStore:
    LISTED: ClassVar[int] = 50
    # A statement takes 32767 values, and a row has eight.
    BATCH: ClassVar[int] = 1000

    async def save(self, visits: Sequence[Visit]) -> None:
        """Set the hours' totals. Saving the same ones twice changes nothing."""
        async with database_session() as session:
            for batch in batched(visits, self.BATCH, strict=False):
                await session.execute(self._upsert(batch))
            await session.commit()

    @staticmethod
    def _upsert(visits: Sequence[Visit]) -> Insert:
        statement = insert(ChatVisitRow).values(
            [
                {
                    'hour': visit.hour,
                    'address': visit.address,
                    'command_name': visit.command,
                    'outcome': visit.outcome,
                    'count': visit.count,
                }
                for visit in visits
            ]
        )
        count = func.greatest(ChatVisitRow.count, statement.excluded.count)
        return statement.on_conflict_do_update(
            constraint='uq_chat_visit', set_={'count': count, 'updated_at': func.now()}
        )

    async def busiest(self, since: datetime) -> list[Visitor]:
        """Who asked the most first."""
        asked = func.sum(ChatVisitRow.count)
        refused = asked.filter(ChatVisitRow.outcome == VisitOutcome.REFUSED)
        query = (
            select(
                ChatVisitRow.address, asked, func.coalesce(refused, 0), func.max(ChatVisitRow.hour)
            )
            .where(ChatVisitRow.hour >= since)
            .group_by(ChatVisitRow.address)
            .order_by(asked.desc(), ChatVisitRow.address)
            .limit(self.LISTED)
        )
        async with database_session() as session:
            rows = await session.execute(query)
            return [
                Visitor(address=address, asked=total, refused=over, last_hour=last)
                for address, total, over, last in rows
            ]

    async def forget(self, before: datetime) -> None:
        async with database_session() as session:
            await session.execute(delete(ChatVisitRow).where(ChatVisitRow.hour < before))
            await session.commit()
