from sqlalchemy import ColumnElement, and_, exists, func, select

from bot.domain.models.chats.announcement import Target
from bot.domain.models.chats.chat_config import ChatPolicy, ChatType
from bot.domain.models.command.config import Platform
from bot.domain.models.people.global_block import BlockKind
from bot.infrastructure.database.config_tables import ChatRow, CommandOverrideRow
from bot.infrastructure.database.database import database_session
from bot.infrastructure.database.switch_tables import GlobalBlockRow

# An admin turns announcements off as any command: ,config off avisos.
ANNOUNCEMENTS = 'avisos'


class SqlAudienceStore:
    """The groups an announcement may go to."""

    async def groups(self, platform: Platform) -> list[tuple[Target, bool]]:
        """Each group the bot is in, and whether it takes announcements."""
        query = (
            select(ChatRow.id, ChatRow.native_id, self.takes_announcements())
            .where(ChatRow.platform == platform, self.is_present())
            .order_by(ChatRow.id)
        )
        async with database_session() as session:
            rows = await session.execute(query)
            return [(Target(id_, platform, native_id), takes) for id_, native_id, takes in rows]

    @staticmethod
    def is_present() -> ColumnElement[bool]:
        return and_(ChatRow.type == ChatType.GROUP.value, ChatRow.left_at.is_(None))

    @staticmethod
    def takes_announcements() -> ColumnElement[bool]:
        """What ,config shows for the command, unless the bot ignores the group."""
        override = (
            select(CommandOverrideRow.enabled)
            .where(
                CommandOverrideRow.chat_id == ChatRow.id,
                CommandOverrideRow.command_name == ANNOUNCEMENTS,
            )
            .scalar_subquery()
        )
        blocked = exists().where(
            GlobalBlockRow.platform == ChatRow.platform,
            GlobalBlockRow.kind == BlockKind.GROUP,
            GlobalBlockRow.native_id == ChatRow.native_id,
        )
        return and_(
            func.coalesce(override, ChatRow.default_policy == ChatPolicy.OPEN.value), ~blocked
        )
