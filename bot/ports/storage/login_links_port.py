from typing import Protocol

from bot.domain.models.people.member_session import MemberSession


class LoginLinksPort(Protocol):
    async def create(self, session: MemberSession) -> str: ...
