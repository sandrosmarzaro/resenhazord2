from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime
from typing import Any, ClassVar
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bot.domain.models.chats.announcement import (
    Announcement,
    AnnouncementStatus,
    Attachment,
    DeliveryStatus,
    StopReason,
    Target,
)
from bot.domain.models.people.audit_entry import Change
from bot.infrastructure.announcements.announcement_closing import close_when_done
from bot.infrastructure.announcements.announcement_reading import read_announcements
from bot.infrastructure.announcements.announcement_tables import (
    AnnouncementRow,
    AttachmentRow,
    DeliveryRow,
)
from bot.infrastructure.database.audit_store import SqlAuditStore
from bot.infrastructure.database.database import Database


class SqlAnnouncementStore:
    """The announcements. Each change is saved together with its audit entry."""

    MAX_LISTED: ClassVar[int] = 50
    _RETRACTABLE: ClassVar[frozenset[str]] = frozenset(
        {AnnouncementStatus.STOPPED, AnnouncementStatus.DONE, AnnouncementStatus.RETRACTED}
    )

    async def latest(self) -> list[Announcement]:
        # The ids are UUIDv7, so they sort by time.
        query = select(AnnouncementRow).order_by(AnnouncementRow.id.desc()).limit(self.MAX_LISTED)
        async with Database.session() as session:
            return await read_announcements(session, list(await session.scalars(query)))

    async def find(self, announcement_id: UUID) -> Announcement | None:
        async with Database.session() as session:
            row = await session.get(AnnouncementRow, announcement_id)
            return (await read_announcements(session, [row]))[0] if row else None

    async def write(self, actor: str, draft: Announcement) -> bool:
        """Save a new draft or change it. False once it was sent."""
        async with Database.session() as session:
            row = await session.get(AnnouncementRow, draft.id, with_for_update=True)
            if row and row.status != AnnouncementStatus.DRAFT:
                return False
            before = self._described(row) if row else None
            if row is None:
                row = AnnouncementRow(id=draft.id, status=draft.status, created_by=actor)
                session.add(row)
            row.text = draft.text
            row.audience = {'platforms': list(draft.platforms)}
            action = 'announcement.edit' if before else 'announcement.create'
            await self._audit(session, actor, action, before, self._described(row))
            await session.commit()
            return True

    async def delete(self, actor: str, announcement_id: UUID) -> bool:
        """False unless it is a draft. A sent one is kept, as its deliveries are."""
        async with Database.session() as session:
            row = await session.get(AnnouncementRow, announcement_id, with_for_update=True)
            if row is None or row.status != AnnouncementStatus.DRAFT:
                return False
            await self._audit(session, actor, 'announcement.delete', self._described(row), None)
            await session.delete(row)
            await session.commit()
            return True

    async def send(self, actor: str, announcement: Announcement, targets: Sequence[Target]) -> bool:
        """Start a draft with these chats. False if it already started."""
        async with Database.session() as session:
            row = await session.get(AnnouncementRow, announcement.id, with_for_update=True)
            # Edited since it was read, the chats may be the wrong ones.
            if row is None or await read_announcements(session, [row]) != [announcement]:
                return False
            before = self._described(row)
            row.status, row.scheduled_for = AnnouncementStatus.SENDING, None
            session.add_all(
                DeliveryRow(
                    announcement_id=row.id,
                    target=target.id,
                    platform=target.platform,
                    status=DeliveryStatus.WAITING,
                )
                for target in targets
            )
            after = self._described(row) | {'chats': len(targets)}
            await self._audit(session, actor, 'announcement.send', before, after)
            await session.commit()
            return True

    async def resume(self, actor: str, announcement_id: UUID) -> bool:
        """Go on with a stopped one, trying again the chats that surely didn't get it."""
        async with Database.session() as session:
            row = await session.get(AnnouncementRow, announcement_id, with_for_update=True)
            if row is None or row.status != AnnouncementStatus.STOPPED:
                return False
            before = self._described(row)
            row.status, row.stop_reason = AnnouncementStatus.SENDING, None
            await session.execute(
                update(DeliveryRow)
                .where(
                    DeliveryRow.announcement_id == row.id,
                    DeliveryRow.status == DeliveryStatus.FAILED,
                )
                .values(status=DeliveryStatus.WAITING, error=None)
            )
            # Stopped at its last chat, there may be nothing left.
            await close_when_done(session, row.id)
            after = self._described(row)
            await self._audit(session, actor, 'announcement.resume', before, after)
            await session.commit()
            return True

    async def stop(self, actor: str, announcement_id: UUID, reason: StopReason) -> bool:
        async with Database.session() as session:
            row = await session.get(AnnouncementRow, announcement_id, with_for_update=True)
            if row is None or row.status != AnnouncementStatus.SENDING:
                return False
            before = self._described(row)
            row.status, row.stop_reason = AnnouncementStatus.STOPPED, reason
            after = self._described(row) | {'stop_reason': reason}
            await self._audit(session, actor, 'announcement.stop', before, after)
            await session.commit()
            return True

    async def schedule(self, actor: str, announcement_id: UUID, moment: datetime | None) -> bool:
        """Leave a draft to start by itself, or make a scheduled one a draft again."""
        expected = AnnouncementStatus.DRAFT if moment else AnnouncementStatus.SCHEDULED
        async with Database.session() as session:
            row = await session.get(AnnouncementRow, announcement_id, with_for_update=True)
            if row is None or row.status != expected:
                return False
            before = self._described(row)
            row.status = AnnouncementStatus.SCHEDULED if moment else AnnouncementStatus.DRAFT
            row.scheduled_for = moment
            action = 'announcement.schedule' if moment else 'announcement.unschedule'
            await self._audit(session, actor, action, before, self._described(row))
            await session.commit()
            return True

    async def scheduled(self) -> list[Announcement]:
        """The next to start first."""
        query = (
            select(AnnouncementRow)
            .where(AnnouncementRow.status == AnnouncementStatus.SCHEDULED)
            .order_by(AnnouncementRow.scheduled_for)
        )
        async with Database.session() as session:
            return await read_announcements(session, list(await session.scalars(query)))

    async def attach(
        self, actor: str, announcement_id: UUID, attachment: Attachment | None
    ) -> bool:
        """Replace a draft's attachment, or take it off. False once it was sent."""
        async with Database.session() as session:
            row = await session.get(AnnouncementRow, announcement_id, with_for_update=True)
            if row is None or row.status != AnnouncementStatus.DRAFT:
                return False
            replaced = await session.scalar(
                delete(AttachmentRow)
                .where(AttachmentRow.announcement_id == announcement_id)
                .returning(AttachmentRow.filename)
            )
            if attachment:
                session.add(AttachmentRow(announcement_id=announcement_id, **asdict(attachment)))
            after = self._described(row) | {'attachment': attachment and attachment.filename}
            before = after | {'attachment': replaced}
            await self._audit(session, actor, 'announcement.edit', before, after)
            await session.commit()
            return True

    async def retract(self, actor: str, announcement_id: UUID) -> bool:
        """Start deleting it for everyone. Asked again, it retries what was kept."""
        async with Database.session() as session:
            row = await session.get(AnnouncementRow, announcement_id, with_for_update=True)
            if row is None or row.status not in self._RETRACTABLE:
                return False
            before = self._described(row)
            row.status = AnnouncementStatus.RETRACTING
            await session.execute(
                update(DeliveryRow)
                .where(
                    DeliveryRow.announcement_id == row.id,
                    DeliveryRow.status == DeliveryStatus.KEPT,
                )
                .values(status=DeliveryStatus.SENT, error=None)
            )
            await close_when_done(session, row.id)
            after = self._described(row)
            await self._audit(session, actor, 'announcement.retract', before, after)
            await session.commit()
            return True

    @staticmethod
    def _described(row: AnnouncementRow) -> dict[str, Any]:
        at = row.scheduled_for and row.scheduled_for.isoformat()
        return {'text': row.text, **row.audience, 'status': row.status, 'at': at}

    @staticmethod
    async def _audit(
        session: AsyncSession,
        actor: str,
        action: str,
        before: dict[str, Any] | None,
        after: dict[str, Any] | None,
    ) -> None:
        await SqlAuditStore.record(session, Change(actor, action, 'announcement', before, after))
