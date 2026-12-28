from collections.abc import Sequence
from datetime import datetime
from itertools import batched
from typing import ClassVar

from sqlalchemy import delete, func
from sqlalchemy.dialects.postgresql import Insert, insert

from bot.domain.models.usage.moment import Visit
from bot.infrastructure.database.database import database_session
from bot.infrastructure.usage.moment_tables import ChatVisitRow


class SqlVisitStore:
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

    async def forget(self, before: datetime) -> None:
        async with database_session() as session:
            await session.execute(delete(ChatVisitRow).where(ChatVisitRow.hour < before))
            await session.commit()
