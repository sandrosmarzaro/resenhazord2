from collections.abc import Sequence
from datetime import datetime
from typing import ClassVar

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from bot.domain.models.moment import Visit, VisitOutcome
from bot.domain.models.usage_map import Visitor
from bot.infrastructure.database import Database
from bot.infrastructure.moment_tables import ChatVisitRow


class SqlVisitStore:
    LISTED: ClassVar[int] = 50

    async def save(self, visits: Sequence[Visit]) -> None:
        """Set the hours' totals. Saving the same ones twice changes nothing."""
        if not visits:
            return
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
        async with Database.session() as session:
            await session.execute(
                statement.on_conflict_do_update(
                    constraint='uq_chat_visit', set_={'count': count, 'updated_at': func.now()}
                )
            )
            await session.commit()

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
        async with Database.session() as session:
            rows = await session.execute(query)
            return [
                Visitor(address=address, asked=total, refused=over, last_hour=last)
                for address, total, over, last in rows
            ]

    async def forget(self, before: datetime) -> None:
        async with Database.session() as session:
            await session.execute(delete(ChatVisitRow).where(ChatVisitRow.hour < before))
            await session.commit()
