from dataclasses import asdict
from uuid import UUID

from sqlalchemy import delete, select

from bot.domain.models.chats.announcement import (
    Announcement,
    AnnouncementStatus,
    Attachment,
    AttachmentKind,
)
from bot.infrastructure.announcements.announcement_change import (
    AnnouncementChange,
    audit,
    described,
)
from bot.infrastructure.announcements.announcement_tables import AnnouncementRow, AttachmentRow
from bot.infrastructure.database.database import database_session


class SqlDraftStore:
    """What is still being written. Each change is saved together with its audit entry."""

    async def write(self, actor: str, draft: Announcement) -> bool:
        """Save a new draft or change it. False once it was sent."""
        async with database_session() as session:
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


class SqlAttachmentStore:
    async def replace(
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

    async def of(self, announcement_id: UUID) -> Attachment | None:
        query = select(AttachmentRow).where(AttachmentRow.announcement_id == announcement_id)
        async with database_session() as session:
            row = await session.scalar(query)
            if row is None:
                return None
            return Attachment(AttachmentKind(row.kind), row.filename, row.mimetype, row.data or b'')
