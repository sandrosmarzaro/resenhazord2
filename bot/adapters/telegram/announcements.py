import asyncio
from typing import ClassVar

from telegram import Bot
from telegram.error import BadRequest, Forbidden, NetworkError, RetryAfter

from bot.adapters.telegram.adapter import TelegramBotAdapter
from bot.adapters.telegram.formatter import WhatsAppHtmlFormatter
from bot.domain.models.chats.announcement import AttachmentKind, Notice, PersonRefusedError
from bot.ports.platform.telegram_port import TelegramKind, TelegramOutbound


class TelegramAnnouncements:
    _KINDS: ClassVar[frozendict[AttachmentKind, TelegramKind]] = frozendict(
        {
            AttachmentKind.IMAGE: TelegramKind.PHOTO,
            AttachmentKind.VIDEO: TelegramKind.VIDEO,
            AttachmentKind.AUDIO: TelegramKind.AUDIO,
            AttachmentKind.DOCUMENT: TelegramKind.DOCUMENT,
        }
    )

    def __init__(self, bot: Bot) -> None:
        self._bot = bot

    # A person's id is the id of their private chat too.
    async def send(self, chat: str, notice: Notice) -> str:
        message = self._outbound(chat, notice)
        adapter = TelegramBotAdapter(self._bot)
        try:
            try:
                return await adapter.send(message)
            except RetryAfter as limit:
                await asyncio.sleep(self._seconds(limit))
                return await adapter.send(message)
        except Forbidden as error:
            raise PersonRefusedError from error
        except BadRequest:
            # A refusal, though the library files it under network errors.
            raise
        except NetworkError as error:
            # The connection broke with the message on its way.
            raise TimeoutError from error

    async def retract(self, chat: str, message_id: str) -> None:
        await self._bot.delete_message(int(chat), int(message_id))

    @classmethod
    def _outbound(cls, chat: str, notice: Notice) -> TelegramOutbound:
        text = WhatsAppHtmlFormatter.to_html(notice.text)
        attachment = notice.attachment
        if attachment is None:
            return TelegramOutbound(kind=TelegramKind.TEXT, chat_id=int(chat), text=text)
        return TelegramOutbound(
            kind=cls._KINDS[attachment.kind],
            chat_id=int(chat),
            text=text,
            buffer=attachment.data,
            filename=attachment.filename,
        )

    @staticmethod
    def _seconds(limit: RetryAfter) -> float:
        wait = limit.retry_after
        return wait if isinstance(wait, int) else wait.total_seconds()
