from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from bot.domain.models.command.config import Platform
from bot.domain.models.people.audit_entry import Change
from bot.domain.models.people.global_block import BlockKind, GlobalBlock
from bot.infrastructure.database.audit_store import SqlAuditStore
from bot.infrastructure.database.database import database_session
from bot.infrastructure.database.switch_tables import GlobalBlockRow


class SqlBlockStore:
    async def add(self, actor: str, block: GlobalBlock) -> bool:
        """False if it was already blocked. Blocking again adds a LID missing at first."""
        new = insert(GlobalBlockRow).values(
            id=block.id,
            platform=block.platform,
            kind=block.kind,
            native_id=block.native_id,
            alt_id=block.alt_id,
        )
        async with database_session() as session:
            saved = await session.scalar(
                new.on_conflict_do_update(
                    constraint='uq_global_block_platform_native',
                    set_={'alt_id': new.excluded.alt_id},
                    where=GlobalBlockRow.alt_id.is_(None) & new.excluded.alt_id.is_not(None),
                ).returning(GlobalBlockRow.id)
            )
            if saved is None:
                return False
            after = self._described(block)
            # Another id is the block that was already there.
            before = None if saved == block.id else after | {'alt_id': None}
            await SqlAuditStore.record(
                session, Change(actor, 'block.add', self._target(block), before, after)
            )
            await session.commit()
            return True

    async def remove(self, actor: str, block_id: UUID) -> bool:
        async with database_session() as session:
            row = await session.scalar(
                delete(GlobalBlockRow)
                .where(GlobalBlockRow.id == block_id)
                .returning(GlobalBlockRow)
            )
            if row is None:
                return False
            block = self._block(row)
            before = self._described(block)
            await SqlAuditStore.record(
                session, Change(actor, 'block.remove', self._target(block), before, None)
            )
            await session.commit()
            return True

    @classmethod
    async def load(cls, session: AsyncSession) -> tuple[GlobalBlock, ...]:
        """The newest first, read along with the other switches."""
        rows = await session.scalars(select(GlobalBlockRow).order_by(GlobalBlockRow.id.desc()))
        return tuple(map(cls._block, rows))

    @staticmethod
    def _block(row: GlobalBlockRow) -> GlobalBlock:
        return GlobalBlock(
            row.id, Platform(row.platform), BlockKind(row.kind), row.native_id, row.alt_id
        )

    @staticmethod
    def _target(block: GlobalBlock) -> str:
        return f'{block.platform}:{block.kind}'

    @staticmethod
    def _described(block: GlobalBlock) -> dict[str, str | None]:
        return {'native_id': block.native_id, 'alt_id': block.alt_id}
