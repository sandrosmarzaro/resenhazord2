from collections.abc import Iterator
from contextlib import contextmanager
from io import BytesIO
from typing import Any, ClassVar

from telegram import Bot, ChatMemberRestricted, InputFile, ReactionTypeEmoji
from telegram.constants import ChatAction, ChatMemberStatus, ParseMode

from bot.domain.models.people.member_session import MemberRole
from bot.ports.platform.telegram_port import TelegramKind, TelegramOutbound


class TelegramBotAdapter:
    _ADMIN_STATUSES: ClassVar[frozenset[str]] = frozenset(
        {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER}
    )
    _GONE_STATUSES: ClassVar[frozenset[str]] = frozenset(
        {ChatMemberStatus.LEFT, ChatMemberStatus.BANNED}
    )
    _MEDIA_KWARG: ClassVar[frozendict[TelegramKind, str]] = frozendict(
        {
            TelegramKind.PHOTO: 'photo',
            TelegramKind.VIDEO: 'video',
            TelegramKind.AUDIO: 'audio',
            TelegramKind.VOICE: 'voice',
            TelegramKind.DOCUMENT: 'document',
            TelegramKind.STICKER: 'sticker',
            TelegramKind.ANIMATION: 'animation',
        }
    )

    def __init__(self, bot: Bot) -> None:
        self._bot = bot

    async def send(self, outbound: TelegramOutbound) -> str:
        # The id is what a later ,bug quoting this message finds the command by.
        if outbound.kind == TelegramKind.TEXT:
            message = await self._bot.send_message(
                chat_id=outbound.chat_id,
                text=outbound.text or '',
                parse_mode=ParseMode.HTML,
            )
            return str(message.message_id)
        return await self._send_media(outbound)

    async def send_typing(self, chat_id: int) -> None:
        await self._bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)

    async def react(self, chat_id: int, message_id: int, emoji: str) -> None:
        await self._bot.set_message_reaction(
            chat_id=chat_id, message_id=message_id, reaction=[ReactionTypeEmoji(emoji=emoji)]
        )

    async def is_chat_admin(self, chat_id: int, user_id: int) -> bool:
        member = await self._bot.get_chat_member(chat_id, user_id)
        return member.status in self._ADMIN_STATUSES

    async def standing(self, chat: str, person: str) -> MemberRole | None:
        member = await self._bot.get_chat_member(int(chat), int(person))
        if member.status in self._ADMIN_STATUSES:
            return MemberRole.ADMIN
        # Someone restricted may still be in the group, or may have left it that way.
        outside = isinstance(member, ChatMemberRestricted) and not member.is_member
        if outside or member.status in self._GONE_STATUSES:
            return None
        return MemberRole.MEMBER

    async def _send_media(self, outbound: TelegramOutbound) -> str:
        method = getattr(self._bot, f'send_{outbound.kind.value}')
        with self._media(outbound) as media:
            kwargs: dict[str, Any] = {
                'chat_id': outbound.chat_id,
                self._MEDIA_KWARG[outbound.kind]: media,
            }
            if outbound.text and outbound.kind != TelegramKind.STICKER:
                kwargs['caption'] = outbound.text
                kwargs['parse_mode'] = ParseMode.HTML
            message = await method(**kwargs)
        return str(message.message_id)

    @classmethod
    @contextmanager
    def _media(cls, outbound: TelegramOutbound) -> Iterator[str | InputFile | bytes]:
        if outbound.path is None:
            yield cls._resolve_media(outbound)
            return
        # httpx streams the open handle, so the core never holds the video (#462). The
        # spool entry goes at once: the handle keeps it readable until the upload ends.
        with outbound.path.open('rb') as file:
            outbound.path.unlink()
            yield InputFile(file, filename=outbound.filename, read_file_handle=False)

    @staticmethod
    def _resolve_media(outbound: TelegramOutbound) -> str | InputFile | bytes:
        if outbound.url is not None:
            return outbound.url
        if outbound.buffer is None:
            message = f'TelegramOutbound(kind={outbound.kind}) missing both url and buffer'
            raise ValueError(message)
        if outbound.filename is not None:
            return InputFile(BytesIO(outbound.buffer), filename=outbound.filename)
        return outbound.buffer
