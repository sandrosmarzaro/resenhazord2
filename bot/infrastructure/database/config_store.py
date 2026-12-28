from functools import singledispatch
from uuid import UUID

from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from bot.domain.models.chats.chat_config import (
    Block,
    ChatConfig,
    ChatKey,
    ChatPolicy,
    CommandToggle,
    ConfigChange,
    DevAccess,
    Unblock,
)
from bot.domain.models.people.blocked_member import BlockedMember
from bot.infrastructure.database.config_tables import BlockedUserRow, ChatRow, CommandOverrideRow
from bot.infrastructure.database.database import database_session


async def upsert_chat(session: AsyncSession, key: ChatKey, **fields: str | bool | None) -> UUID:
    result = await session.execute(
        insert(ChatRow)
        .values(platform=key.platform, native_id=key.native_id, type=key.type.value, **fields)
        .on_conflict_do_update(
            constraint='uq_chat_platform_native',
            set_={**fields, 'updated_at': func.now()},
        )
        .returning(ChatRow.id)
    )
    return result.scalar_one()


class SqlConfigStore:
    async def load(self, platform: str, native_id: str) -> ChatConfig:
        async with database_session() as session:
            chat = await self._find(session, platform, native_id)
            if chat is None:
                return ChatConfig()
            overrides = {override.command_name: override.enabled for override in chat.overrides}
            return ChatConfig(
                policy=ChatPolicy(chat.default_policy),
                overrides=overrides,
                dev_admin=chat.dev_admin,
                blocked=tuple(
                    BlockedMember(key=row.user_key, alt_key=row.alt_key)
                    for row in sorted(chat.blocked, key=lambda row: row.user_key)
                ),
            )

    async def apply(self, key: ChatKey, change: ConfigChange) -> None:
        async with database_session() as session:
            await _write(change, session, key)
            await session.commit()

    @staticmethod
    async def _find(session: AsyncSession, platform: str, native_id: str) -> ChatRow | None:
        result = await session.execute(
            select(ChatRow)
            .options(selectinload(ChatRow.overrides), selectinload(ChatRow.blocked))
            .where(ChatRow.platform == platform, ChatRow.native_id == native_id)
        )
        return result.scalar_one_or_none()


@singledispatch
async def _write(change: ConfigChange, session: AsyncSession, key: ChatKey) -> None:
    raise NotImplementedError(type(change).__name__)


@_write.register
async def _(change: ChatPolicy, session: AsyncSession, key: ChatKey) -> None:
    await upsert_chat(session, key, default_policy=change.value)


@_write.register
async def _(change: DevAccess, session: AsyncSession, key: ChatKey) -> None:
    await upsert_chat(session, key, dev_admin=change.enabled)


@_write.register
async def _(change: CommandToggle, session: AsyncSession, key: ChatKey) -> None:
    if change.enabled is None:
        await session.execute(
            delete(CommandOverrideRow).where(
                CommandOverrideRow.chat_id == _chat_id(key),
                CommandOverrideRow.command_name == change.command,
            )
        )
        return
    chat_id = await upsert_chat(session, key)
    # onupdate doesn't fire on a conflict, so updated_at is set by hand.
    await session.execute(
        insert(CommandOverrideRow)
        .values(chat_id=chat_id, command_name=change.command, enabled=change.enabled)
        .on_conflict_do_update(
            constraint='uq_override_chat_command',
            set_={'enabled': change.enabled, 'updated_at': func.now()},
        )
    )


@_write.register
async def _(change: Block, session: AsyncSession, key: ChatKey) -> None:
    chat_id = await upsert_chat(session, key)
    rows = [
        {'chat_id': chat_id, 'user_key': member.key, 'alt_key': member.alt_key}
        for member in change.members
    ]
    await session.execute(
        insert(BlockedUserRow)
        .values(rows)
        .on_conflict_do_nothing(constraint='uq_blocked_chat_user')
    )


@_write.register
async def _(change: Unblock, session: AsyncSession, key: ChatKey) -> None:
    # Either form names the member, so a block set by LID lifts by phone number too.
    keys = set().union(*(member.keys for member in change.members))
    await session.execute(
        delete(BlockedUserRow).where(
            BlockedUserRow.chat_id == _chat_id(key),
            or_(BlockedUserRow.user_key.in_(keys), BlockedUserRow.alt_key.in_(keys)),
        )
    )


def _chat_id(key: ChatKey):
    return (
        select(ChatRow.id)
        .where(ChatRow.platform == key.platform, ChatRow.native_id == key.native_id)
        .scalar_subquery()
    )
