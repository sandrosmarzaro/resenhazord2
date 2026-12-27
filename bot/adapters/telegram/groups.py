from telegram import Bot
from telegram.error import BadRequest, ChatMigrated, Forbidden

from bot.adapters.telegram.adapter import TelegramBotAdapter


async def groups(bot: Bot, known: list[str]) -> dict[str, str]:
    """Which of these the bot is still in. Telegram has no way to list a bot's groups."""
    found: dict[str, str] = {}
    for chat in known:
        try:
            if await TelegramBotAdapter(bot).standing(chat, str(bot.id)) is None:
                continue
            found[chat] = (await bot.get_chat(int(chat))).title or ''
        except BadRequest, ChatMigrated, Forbidden:
            # Thrown out, deleted, or turned into a supergroup with another id.
            continue
    return found
