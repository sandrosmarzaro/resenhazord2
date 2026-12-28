from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, Self
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from bot.domain.models.chats.announcement import AnnouncementStatus
from bot.domain.models.people.audit_entry import Change
from bot.infrastructure.announcements.announcement_tables import AnnouncementRow
from bot.infrastructure.database.audit_store import SqlAuditStore
from bot.infrastructure.database.database import database_session


class AnnouncementChange:
    """One announcement, locked until its change is saved together with the audit entry."""

    def __init__(self, session: AsyncSession, row: AnnouncementRow) -> None:
        self.session = session
        self.row = row
        self.before = described(row)

    @classmethod
    @asynccontextmanager
    async def of(
        cls, announcement_id: UUID, *expected: AnnouncementStatus
    ) -> AsyncIterator[Self | None]:
        """None when it is gone or its status isn't one of the expected."""
        async with database_session() as session:
            row = await session.get(AnnouncementRow, announcement_id, with_for_update=True)
            yield cls(session, row) if row and row.status in expected else None

    async def save(self, actor: str, action: str, **details: object) -> bool:
        after = described(self.row) | details
        await audit(self.session, actor, action, self.before, after)
        await self.session.commit()
        return True


def described(row: AnnouncementRow) -> dict[str, Any]:
    at = row.scheduled_for and row.scheduled_for.isoformat()
    return {'text': row.text, **row.audience, 'status': row.status, 'at': at}


async def audit(
    session: AsyncSession,
    actor: str,
    action: str,
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
) -> None:
    await SqlAuditStore.record(session, Change(actor, action, 'announcement', before, after))
