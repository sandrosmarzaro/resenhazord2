from sqlalchemy import select

from bot.domain.models.chat_config import ChatType
from bot.infrastructure.config_tables import ChatRow
from bot.infrastructure.database import Database


async def known_groups(platform: str) -> list[str]:
    """The groups where someone used the bot or changed its configuration."""
    async with Database.session() as session:
        rows = await session.scalars(
            select(ChatRow.native_id).where(
                ChatRow.platform == platform, ChatRow.type == ChatType.GROUP.value
            )
        )
        return list(rows)
