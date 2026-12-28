from dataclasses import asdict

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from bot.domain.models.chats.switches import Flag
from bot.domain.models.command.config import Platform
from bot.domain.models.people.audit_entry import Change
from bot.infrastructure.database.audit_store import SqlAuditStore
from bot.infrastructure.database.database import database_session
from bot.infrastructure.database.switch_tables import FlagRow


class SqlFlagStore:
    """The flags in Postgres. Each change is saved together with its audit entry."""

    async def set(self, actor: str, flag: Flag) -> None:
        async with database_session() as session:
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

    async def clear(self, actor: str, name: str, platform: Platform) -> bool:
        """Forget the flag, which leaves it on. False if there was none."""
        async with database_session() as session:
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

    @classmethod
    async def _locked_flag(
        cls, session: AsyncSession, name: str, platform: Platform
    ) -> Flag | None:
        row = await session.scalar(
            select(FlagRow)
            .where(FlagRow.name == name, FlagRow.platform == platform)
            .with_for_update()
        )
        return read_flag(row) if row else None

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


def read_flag(row: FlagRow) -> Flag:
    return Flag(row.name, row.enabled, Platform(row.platform), row.reason)
