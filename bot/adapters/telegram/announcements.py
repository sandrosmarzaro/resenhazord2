import asyncio

from telegram import Bot
from telegram.error import BadRequest, NetworkError, RetryAfter

from bot.adapters.telegram.adapter import TelegramBotAdapter
from bot.adapters.telegram.formatter import WhatsAppHtmlFormatter
from bot.ports.telegram_port import TelegramKind, TelegramOutbound


async def announce(bot: Bot, chat: str, text: str, _message_id: str) -> str:
    message = TelegramOutbound(
        kind=TelegramKind.TEXT, chat_id=int(chat), text=WhatsAppHtmlFormatter.to_html(text)
    )
    adapter = TelegramBotAdapter(bot)
    try:
        try:
            return await adapter.send(message)
        except RetryAfter as limit:
            await asyncio.sleep(_seconds(limit))
            return await adapter.send(message)
    except BadRequest:
        # A refusal, though the library files it under network errors.
        raise
    except NetworkError as error:
        # The connection broke with the message on its way.
        raise TimeoutError from error


def _seconds(limit: RetryAfter) -> float:
    wait = limit.retry_after
    return wait if isinstance(wait, int) else wait.total_seconds()
