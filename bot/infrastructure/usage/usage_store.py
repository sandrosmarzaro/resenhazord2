from collections.abc import Sequence
from datetime import date

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

from bot.domain.models.chats.chat_config import ChatKey
from bot.domain.models.usage.traffic import Tally
from bot.domain.models.usage.usage import Usage
from bot.infrastructure.database.config_store import upsert_chat
from bot.infrastructure.database.config_tables import ChatRow
from bot.infrastructure.database.database import database_session
from bot.infrastructure.usage.usage_tables import CommandUsageRow


class SqlUsageStore:
    async def save(self, day: date, usages: Sequence[Usage]) -> None:
        """Set the day's totals. Saving the same ones twice changes nothing."""
        if not usages:
            return
        async with database_session() as session:
            chats = {usage.chat for usage in usages}
            chat_ids = {chat: await upsert_chat(session, chat) for chat in chats}
            statement = insert(CommandUsageRow).values(
                [
                    {
                        'chat_id': chat_ids[usage.chat],
                        'command_name': usage.command,
                        'day': day,
                        'count': usage.count,
                    }
                    for usage in usages
                ]
            )
            # The greatest: a Redis that lost its data counts the day again from zero.
            count = func.greatest(CommandUsageRow.count, statement.excluded.count)
            await session.execute(
                statement.on_conflict_do_update(
                    constraint='uq_usage_chat_command_day',
                    set_={'count': count, 'updated_at': func.now()},
                )
            )
            await session.execute(
                update(ChatRow)
                .where(ChatRow.id.in_(chat_ids.values()))
                .values(last_seen_on=func.greatest(ChatRow.last_seen_on, day))
            )
            await session.commit()

    async def ranking(self, since: date, chat: ChatKey | None = None) -> list[Tally]:
        """Each command's total, the most used first, in one chat or in all of them."""
        total = func.sum(CommandUsageRow.count).label('total')
        query = (
            select(CommandUsageRow.command_name, total)
            .where(CommandUsageRow.day >= since)
            .group_by(CommandUsageRow.command_name)
            .order_by(total.desc(), CommandUsageRow.command_name)
        )
        if chat is not None:
            query = query.join(ChatRow).where(
                ChatRow.platform == chat.platform, ChatRow.native_id == chat.native_id
            )
        async with database_session() as session:
            rows = await session.execute(query)
            return [Tally(name=name, count=count) for name, count in rows]
