from dataclasses import asdict
from typing import ClassVar
from uuid import UUID

from sqlalchemy import select

from bot.domain.models.chats.switches import Maintenance, Switches
from bot.domain.models.people.audit_entry import Change
from bot.infrastructure.database.audit_store import SqlAuditStore
from bot.infrastructure.database.block_store import SqlBlockStore
from bot.infrastructure.database.database import database_session
from bot.infrastructure.database.flag_store import read_flag
from bot.infrastructure.database.switch_tables import FlagRow, MaintenanceRow


class SqlSwitchStore:
    """The switches in Postgres. Each change is saved together with its audit entry."""

    # The table has one row, so it always has the same id.
    _MAINTENANCE_ID: ClassVar[UUID] = UUID(int=1)

    async def load(self) -> Switches:
        async with database_session() as session:
            flags = await session.scalars(select(FlagRow).order_by(FlagRow.name, FlagRow.platform))
            row = await session.get(MaintenanceRow, self._MAINTENANCE_ID)
            blocks = await SqlBlockStore.load(session)
            return Switches(tuple(map(read_flag, flags)), self._maintenance(row), blocks)

    async def set_maintenance(self, actor: str, maintenance: Maintenance) -> None:
        async with database_session() as session:
            row = await session.get(MaintenanceRow, self._MAINTENANCE_ID, with_for_update=True)
            before = self._maintenance(row)
            await session.merge(MaintenanceRow(id=self._MAINTENANCE_ID, **asdict(maintenance)))
            await SqlAuditStore.record(
                session,
                Change(
                    actor=actor,
                    action='maintenance.set',
                    target='maintenance',
                    before=asdict(before),
                    after=asdict(maintenance),
                ),
            )
            await session.commit()

    @staticmethod
    def _maintenance(row: MaintenanceRow | None) -> Maintenance:
        return Maintenance(row.enabled, row.message) if row else Maintenance()
