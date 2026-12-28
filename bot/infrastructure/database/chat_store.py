from datetime import date
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bot.domain.models.chats.chat_config import ChatKey, ChatType
from bot.domain.models.chats.known_chat import ChatUse, KnownChat
from bot.domain.models.command.config import Platform
from bot.domain.models.people.audit_entry import Change
from bot.infrastructure.database.audit_store import SqlAuditStore
from bot.infrastructure.database.config_store import upsert_chat
from bot.infrastructure.database.config_tables import ChatRow
from bot.infrastructure.database.database import database_session
from bot.infrastructure.usage.usage_tables import CommandUsageRow


class SqlChatStore:
    """The groups the bot is in. One it left keeps its configuration, in case it comes back."""

    async def names(self, platform: str) -> dict[str, str]:
        """Each group's name by its id in the platform, empty when nobody knows it."""
        query = select(ChatRow.native_id, ChatRow.name).where(
            ChatRow.platform == platform, *self._present()
        )
        async with database_session() as session:
            return {native_id: name or '' for native_id, name in await session.execute(query)}

    async def ranked(self, since: date) -> list[ChatUse]:
        """Every group with its commands since the date, the most used first."""
        uses = func.coalesce(func.sum(CommandUsageRow.count), 0).label('uses')
        query = (
            select(ChatRow, uses)
            .outerjoin(
                CommandUsageRow,
                (CommandUsageRow.chat_id == ChatRow.id) & (CommandUsageRow.day >= since),
            )
            .where(*self._present())
            .group_by(ChatRow.id)
            .order_by(uses.desc(), func.lower(ChatRow.name).nulls_last(), ChatRow.id)
        )
        async with database_session() as session:
            return [ChatUse(self._chat(row), count) for row, count in await session.execute(query)]

    async def replace(self, platform: Platform, names: dict[str, str]) -> None:
        """Keep these groups, and count the platform's others as left."""
        async with database_session() as session:
            await self._leave(session, platform, ChatRow.native_id.not_in(names))
            for native_id, name in names.items():
                key = ChatKey(platform, native_id, ChatType.GROUP)
                await upsert_chat(session, key, name=name, left_at=None)
            await session.commit()

    async def find(self, chat_id: UUID) -> KnownChat | None:
        query = select(ChatRow).where(ChatRow.id == chat_id, *self._present())
        async with database_session() as session:
            row = await session.scalar(query)
            return self._chat(row) if row else None

    async def leave(self, actor: str, chat: KnownChat) -> None:
        async with database_session() as session:
            await self._leave(session, chat.platform, ChatRow.id == chat.id)
            before = {'native_id': chat.native_id, 'name': chat.name}
            change = Change(actor, 'chat.leave', chat.platform, before, None)
            await SqlAuditStore.record(session, change)
            await session.commit()

    @classmethod
    async def _leave(cls, session: AsyncSession, platform: Platform, condition) -> None:
        await session.execute(
            update(ChatRow)
            .where(ChatRow.platform == platform, condition, *cls._present())
            .values(left_at=func.now())
        )

    @staticmethod
    def _present():
        # Someone's private chat with the bot isn't listed anywhere.
        return ChatRow.type == ChatType.GROUP.value, ChatRow.left_at.is_(None)

    @staticmethod
    def _chat(row: ChatRow) -> KnownChat:
        platform = Platform(row.platform)
        return KnownChat(row.id, platform, row.native_id, row.name or '', row.last_seen_on)
