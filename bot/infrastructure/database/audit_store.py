from collections.abc import Awaitable, Callable
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import ClassVar

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.data.platform.panel import MAX_LISTED
from bot.domain.models.people.audit_entry import AuditEntry, Change
from bot.infrastructure.database.database import database_session
from bot.infrastructure.database.switch_tables import AuditEntryRow


class SqlAuditStore:
    RETENTION: ClassVar[timedelta] = timedelta(days=365)

    async def latest(self) -> list[AuditEntry]:
        # The ids are UUIDv7, so they sort by time.
        query = select(AuditEntryRow).order_by(AuditEntryRow.id.desc()).limit(MAX_LISTED)
        async with database_session() as session:
            return [self._entry(row) for row in await session.scalars(query)]

    @classmethod
    async def around(cls, change: Change, make: Callable[[], Awaitable[bool]]) -> bool:
        """Record a change made in MongoDB, which shares no transaction with this database.

        The entry is written first and committed last, so an audit that can't be written
        stops the change.
        """
        async with database_session() as session:
            await cls.record(session, change)
            changed = await make()
            if changed:
                await session.commit()
            return changed

    @classmethod
    async def record(cls, session: AsyncSession, change: Change) -> None:
        """Save it in the caller's transaction, and drop the entries past their year."""
        session.add(AuditEntryRow(**asdict(change)))
        kept_since = datetime.now(UTC) - cls.RETENTION
        await session.execute(delete(AuditEntryRow).where(AuditEntryRow.created_at < kept_since))

    @staticmethod
    def _entry(row: AuditEntryRow) -> AuditEntry:
        change = Change(row.actor, row.action, row.target, row.before, row.after)
        return AuditEntry(change, row.created_at)
