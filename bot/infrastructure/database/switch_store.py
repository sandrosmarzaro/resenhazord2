from dataclasses import asdict
from typing import ClassVar
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from bot.domain.models.chats.switches import Flag, Maintenance, Switches
from bot.domain.models.command.config import Platform
from bot.domain.models.people.audit_entry import Change
from bot.infrastructure.database.audit_store import SqlAuditStore
from bot.infrastructure.database.block_store import SqlBlockStore
from bot.infrastructure.database.database import Database
from bot.infrastructure.database.switch_tables import FlagRow, MaintenanceRow


class SqlSwitchStore:
    """The switches in Postgres. Each change is saved together with its audit entry."""

    # The table has one row, so it always has the same id.
    _MAINTENANCE_ID: ClassVar[UUID] = UUID(int=1)

    async def load(self) -> Switches:
        async with Database.session() as session:
            flags = await session.scalars(select(FlagRow).order_by(FlagRow.name, FlagRow.platform))
            row = await session.get(MaintenanceRow, self._MAINTENANCE_ID)
            blocks = await SqlBlockStore.load(session)
            return Switches(tuple(map(self._flag, flags)), self._maintenance(row), blocks)

    async def set_flag(self, actor: str, flag: Flag) -> None:
        async with Database.session() as session:
            before = await self._locked_flag(session, flag.name, flag.platform)
            await session.execute(
                insert(FlagRow)
                .values(**asdict(flag))
                .on_conflict_do_update(
                    constraint='uq_flag_name_platform',
                    set_={
                        'enabled': flag.enabled,
                        'reason': flag.reason,
                        'updated_at': func.now(),
                    },
                )
            )
            await SqlAuditStore.record(session, self._change(actor, 'flag.set', flag, before, flag))
            await session.commit()

    async def clear_flag(self, actor: str, name: str, platform: Platform) -> bool:
        """Forget the flag, which leaves it on. False if there was none."""
        async with Database.session() as session:
            before = await self._locked_flag(session, name, platform)
            if before is None:
                return False
            await session.execute(
                delete(FlagRow).where(FlagRow.name == name, FlagRow.platform == platform)
            )
            await SqlAuditStore.record(
                session, self._change(actor, 'flag.clear', before, before, None)
            )
            await session.commit()
            return True

    async def set_maintenance(self, actor: str, maintenance: Maintenance) -> None:
        async with Database.session() as session:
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

    @classmethod
    async def _locked_flag(
        cls, session: AsyncSession, name: str, platform: Platform
    ) -> Flag | None:
        row = await session.scalar(
            select(FlagRow)
            .where(FlagRow.name == name, FlagRow.platform == platform)
            .with_for_update()
        )
        return cls._flag(row) if row else None

    @staticmethod
    def _change(
        actor: str, action: str, flag: Flag, before: Flag | None, after: Flag | None
    ) -> Change:
        return Change(
            actor=actor,
            action=action,
            target=f'{flag.name}:{flag.platform}',
            before=asdict(before) if before else None,
            after=asdict(after) if after else None,
        )

    @staticmethod
    def _flag(row: FlagRow) -> Flag:
        return Flag(row.name, row.enabled, Platform(row.platform), row.reason)

    @staticmethod
    def _maintenance(row: MaintenanceRow | None) -> Maintenance:
        return Maintenance(row.enabled, row.message) if row else Maintenance()
