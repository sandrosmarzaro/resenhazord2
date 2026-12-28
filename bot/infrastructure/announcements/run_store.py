from collections.abc import Sequence
from datetime import datetime
from typing import ClassVar
from uuid import UUID

from sqlalchemy import update

from bot.domain.models.chats.announcement import (
    Announcement,
    AnnouncementStatus,
    DeliveryStatus,
    StopReason,
    Target,
)
from bot.infrastructure.announcements.announcement_change import AnnouncementChange
from bot.infrastructure.announcements.announcement_closing import close_when_done
from bot.infrastructure.announcements.announcement_reading import read_announcements
from bot.infrastructure.announcements.announcement_tables import DeliveryRow


class SqlAnnouncementStarts:
    """What puts an announcement on its way, each saved together with its audit entry."""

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
            await _redo(change, DeliveryStatus.FAILED, DeliveryStatus.WAITING)
            return await change.save(actor, 'announcement.resume')

    async def schedule(
        self,
        actor: str,
        announcement_id: UUID,
        moment: datetime | None,
        *,
        was: datetime | None = None,
    ) -> bool:
        """Leave a draft to start by itself, or make a scheduled one a draft again.

        With `was`, only while it's still left for that moment.
        """
        draft, scheduled = AnnouncementStatus.DRAFT, AnnouncementStatus.SCHEDULED
        async with AnnouncementChange.of(announcement_id, draft if moment else scheduled) as change:
            if change is None or was not in (None, change.row.scheduled_for):
                return False
            change.row.status = scheduled if moment else draft
            change.row.scheduled_for = moment
            action = 'announcement.schedule' if moment else 'announcement.unschedule'
            return await change.save(actor, action)


class SqlAnnouncementEnds:
    """What takes an announcement back, each saved together with its audit entry."""

    _RETRACTABLE: ClassVar[frozenset[AnnouncementStatus]] = frozenset(
        {AnnouncementStatus.STOPPED, AnnouncementStatus.DONE, AnnouncementStatus.RETRACTED}
    )

    async def stop(self, actor: str, announcement_id: UUID, reason: StopReason) -> bool:
        async with AnnouncementChange.of(announcement_id, AnnouncementStatus.SENDING) as change:
            if change is None:
                return False
            change.row.status, change.row.stop_reason = AnnouncementStatus.STOPPED, reason
            return await change.save(actor, 'announcement.stop', stop_reason=reason)

    async def retract(self, actor: str, announcement_id: UUID) -> bool:
        """Start deleting it for everyone. Asked again, it retries what was kept."""
        async with AnnouncementChange.of(announcement_id, *self._RETRACTABLE) as change:
            if change is None:
                return False
            change.row.status = AnnouncementStatus.RETRACTING
            await _redo(change, DeliveryStatus.KEPT, DeliveryStatus.SENT)
            return await change.save(actor, 'announcement.retract')


async def _redo(change: AnnouncementChange, ended: str, again: str) -> None:
    announcement = change.row.id
    await change.session.execute(
        update(DeliveryRow)
        .where(DeliveryRow.announcement_id == announcement, DeliveryRow.status == ended)
        .values(status=again, error=None)
    )
    # There may be nothing left to do.
    await close_when_done(change.session, announcement)
