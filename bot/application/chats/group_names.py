import asyncio
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import replace
from typing import ClassVar

import structlog

from bot.domain.models.command.config import Platform
from bot.domain.models.people.member_session import MemberSession

logger = structlog.get_logger()

type NameLookup = Callable[[str], Awaitable[str | None]]


class GroupNames:
    """The names groups have now, for the panel's screens."""

    # The page waits on it, and shows a group nobody named without one.
    TIMEOUT_SECONDS: ClassVar[float] = 5.0

    def __init__(self) -> None:
        self._lookups: dict[str, NameLookup] = {}

    def register(self, platform: Platform, lookup: NameLookup) -> None:
        self._lookups[platform] = lookup

    async def of(self, platform: str, chats: Iterable[str]) -> dict[str, str]:
        lookup = self._lookups.get(platform)
        if lookup is None:
            return {}
        asked = list(chats)
        # The bot may have left a group, or the platform may be down.
        answers = await asyncio.gather(
            *(self._name(lookup, chat) for chat in asked), return_exceptions=True
        )
        for answer in answers:
            if isinstance(answer, BaseException):
                logger.warning('group_name_unavailable', error_type=type(answer).__name__)
        return {
            chat: name
            for chat, name in zip(asked, answers, strict=True)
            if isinstance(name, str) and name
        }

    async def named(self, session: MemberSession) -> MemberSession:
        if not session.native_id:
            return session
        names = await self.of(session.platform, [session.native_id])
        return replace(session, name=names.get(session.native_id, ''))

    async def _name(self, lookup: NameLookup, chat: str) -> str | None:
        async with asyncio.timeout(self.TIMEOUT_SECONDS):
            return await lookup(chat)
