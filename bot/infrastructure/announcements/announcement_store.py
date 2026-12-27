from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime
from typing import ClassVar
from uuid import UUID

from sqlalchemy import delete, select, update

from bot.domain.models.chats.announcement import (
    Announcement,
    AnnouncementStatus,
    Attachment,
    DeliveryStatus,
    StopReason,
    Target,
)
from bot.infrastructure.announcements.announcement_change import (
    AnnouncementChange,
    audit,
    described,
)
from bot.infrastructure.announcements.announcement_closing import close_when_done
from bot.infrastructure.announcements.announcement_reading import read_announcements
from bot.infrastructure.announcements.announcement_tables import (
    AnnouncementRow,
    AttachmentRow,
    DeliveryRow,
)
from bot.infrastructure.database.database import Database


class SqlAnnouncementStore:
    """The announcements. Each change is saved together with its audit entry."""

    MAX_LISTED: ClassVar[int] = 50
    _RETRACTABLE: ClassVar[frozenset[AnnouncementStatus]] = frozenset(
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
            before = described(row) if row else None
            if row is None:
                row = AnnouncementRow(id=draft.id, status=draft.status, created_by=actor)
                session.add(row)
            row.text = draft.text
            row.audience = {'platforms': list(draft.platforms)}
            action = 'announcement.edit' if before else 'announcement.create'
            await audit(session, actor, action, before, described(row))
            await session.commit()
            return True

    async def delete(self, actor: str, announcement_id: UUID) -> bool:
        """False unless it is a draft. A sent one is kept, as its deliveries are."""
        async with AnnouncementChange.of(announcement_id, AnnouncementStatus.DRAFT) as change:
            if change is None:
                return False
            await audit(change.session, actor, 'announcement.delete', change.before, None)
            await change.session.delete(change.row)
            await change.session.commit()
            return True

    async def send(self, actor: str, announcement: Announcement, targets: Sequence[Target]) -> bool:
        """Start a draft with these chats. False if it already started."""
        async with AnnouncementChange.of(announcement.id, *AnnouncementStatus) as change:
            # Edited since it was read, the chats may be the wrong ones.
            if change is None or await read_announcements(change.session, [change.row]) != [
                announcement
            ]:
                return False
            change.row.status, change.row.scheduled_for = AnnouncementStatus.SENDING, None
            change.session.add_all(
                DeliveryRow(
                    announcement_id=announcement.id,
                    target=target.id,
                    platform=target.platform,
                    status=DeliveryStatus.WAITING,
                )
                for target in targets
            )
            return await change.save(actor, 'announcement.send', chats=len(targets))

    async def resume(self, actor: str, announcement_id: UUID) -> bool:
        """Go on with a stopped one, trying again the chats that surely didn't get it."""
        async with AnnouncementChange.of(announcement_id, AnnouncementStatus.STOPPED) as change:
            if change is None:
                return False
            change.row.status, change.row.stop_reason = AnnouncementStatus.SENDING, None
            await self._redo(change, DeliveryStatus.FAILED, DeliveryStatus.WAITING)
            return await change.save(actor, 'announcement.resume')

    async def stop(self, actor: str, announcement_id: UUID, reason: StopReason) -> bool:
        async with AnnouncementChange.of(announcement_id, AnnouncementStatus.SENDING) as change:
            if change is None:
                return False
            change.row.status, change.row.stop_reason = AnnouncementStatus.STOPPED, reason
            return await change.save(actor, 'announcement.stop', stop_reason=reason)

    async def schedule(self, actor: str, announcement_id: UUID, moment: datetime | None) -> bool:
        """Leave a draft to start by itself, or make a scheduled one a draft again."""
        draft, scheduled = AnnouncementStatus.DRAFT, AnnouncementStatus.SCHEDULED
        async with AnnouncementChange.of(announcement_id, draft if moment else scheduled) as change:
            if change is None:
                return False
            change.row.status = scheduled if moment else draft
            change.row.scheduled_for = moment
            action = 'announcement.schedule' if moment else 'announcement.unschedule'
            return await change.save(actor, action)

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
        async with AnnouncementChange.of(announcement_id, AnnouncementStatus.DRAFT) as change:
            if change is None:
                return False
            change.before['attachment'] = await change.session.scalar(
                delete(AttachmentRow)
                .where(AttachmentRow.announcement_id == announcement_id)
                .returning(AttachmentRow.filename)
            )
            if attachment:
                row = AttachmentRow(announcement_id=announcement_id, **asdict(attachment))
                change.session.add(row)
            filename = attachment and attachment.filename
            return await change.save(actor, 'announcement.edit', attachment=filename)

    async def retract(self, actor: str, announcement_id: UUID) -> bool:
        """Start deleting it for everyone. Asked again, it retries what was kept."""
        async with AnnouncementChange.of(announcement_id, *self._RETRACTABLE) as change:
            if change is None:
                return False
            change.row.status = AnnouncementStatus.RETRACTING
            await self._redo(change, DeliveryStatus.KEPT, DeliveryStatus.SENT)
            return await change.save(actor, 'announcement.retract')

    @staticmethod
    async def _redo(change: AnnouncementChange, ended: str, again: str) -> None:
        announcement = change.row.id
        await change.session.execute(
            update(DeliveryRow)
            .where(DeliveryRow.announcement_id == announcement, DeliveryRow.status == ended)
            .values(status=again, error=None)
        )
        # There may be nothing left to do.
        await close_when_done(change.session, announcement)
