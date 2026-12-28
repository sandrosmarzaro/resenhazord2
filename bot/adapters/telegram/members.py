from typing import ClassVar

from telegram import Bot, ChatMemberRestricted
from telegram.constants import ChatMemberStatus

from bot.domain.models.people.member_session import MemberRole


class TelegramMembers:
    """Who someone is in a chat."""

    _ADMIN_STATUSES: ClassVar[frozenset[str]] = frozenset(
        {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER}
    )
    _GONE_STATUSES: ClassVar[frozenset[str]] = frozenset(
        {ChatMemberStatus.LEFT, ChatMemberStatus.BANNED}
    )

    def __init__(self, bot: Bot) -> None:
        self._bot = bot

    async def is_admin(self, chat_id: int, user_id: int) -> bool:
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
