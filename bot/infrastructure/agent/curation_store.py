from collections.abc import Awaitable, Callable
from datetime import date, datetime, time
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from bot.data.platform.panel import MAX_LISTED
from bot.domain.constants import BR_TIMEZONE
from bot.domain.models.agent.curation_item import CurationItem, CurationSource
from bot.domain.models.agent.retrieved_example import RetrievedExample
from bot.infrastructure.agent.curation_tables import AgentExampleRow, CurationItemRow
from bot.infrastructure.database.database import database_session


class SqlCurationInbox:
    """What waits for the owner to look at."""

    async def add(self, item: CurationItem) -> None:
        """Keep the item once. A denial also marks the proposal it answers."""
        # The row's own times stop at the day too.
        midnight = datetime.combine(item.day, time.min, BR_TIMEZONE)
        statement = insert(CurationItemRow).values(
            id=item.id,
            source=item.source,
            text=item.text,
            command=item.command,
            confidence=item.confidence,
            day=item.day,
            created_at=midnight,
            updated_at=midnight,
        )
        if item.source is CurationSource.DENIED:
            statement = statement.on_conflict_do_update(
                index_elements=[CurationItemRow.id], set_={'source': item.source}
            )
        else:
            statement = statement.on_conflict_do_nothing()
        async with database_session() as session:
            await session.execute(statement)
            await session.commit()

    async def pending(self) -> list[CurationItem]:
        """The newest days first."""
        query = (
            select(CurationItemRow)
            .order_by(CurationItemRow.day.desc(), CurationItemRow.id)
            .limit(MAX_LISTED)
        )
        async with database_session() as session:
            return [_item(row) for row in await session.scalars(query)]

    async def expire(self, before: date) -> None:
        async with database_session() as session:
            await session.execute(delete(CurationItemRow).where(CurationItemRow.day < before))
            await session.commit()


class SqlCurationVerdicts:
    """What the owner made of each item."""

    async def approve(
        self, item_id: UUID, publish: Callable[[CurationItem], Awaitable[str]]
    ) -> bool:
        """Turn the item into an example with the command it was published with."""
        async with database_session() as session:
            # Locked, so two approvals at once can't publish different commands.
            row = await session.get(CurationItemRow, item_id, with_for_update=True)
            if row is None:
                return False
            command = await publish(_item(row))
            # Merged: a denial that comes after the approval brings the same id back.
            await session.merge(AgentExampleRow(id=row.id, text=row.text, command=command))
            await session.delete(row)
            await session.commit()
            return True

    async def reject(self, item_id: UUID) -> bool:
        async with database_session() as session:
            deleted = await session.execute(
                delete(CurationItemRow)
                .where(CurationItemRow.id == item_id)
                .returning(CurationItemRow.id)
            )
            found = deleted.first() is not None
            await session.commit()
            return found

    async def examples(self) -> list[RetrievedExample]:
        """The approved ones, the latest first."""
        query = select(AgentExampleRow).order_by(AgentExampleRow.updated_at.desc())
        async with database_session() as session:
            return [RetrievedExample(row.text, row.command) for row in await session.scalars(query)]


def _item(row: CurationItemRow) -> CurationItem:
    return CurationItem(
        row.id, CurationSource(row.source), row.text, row.command, row.confidence, row.day
    )
