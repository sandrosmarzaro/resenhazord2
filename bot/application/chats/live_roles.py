import asyncio
from collections.abc import Awaitable, Callable
from typing import ClassVar

import structlog

from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import Platform
from bot.domain.models.people.member_session import MemberRole, MemberSession
from bot.domain.services.group.group_admin import GroupAdminService

logger = structlog.get_logger()

# (chat, person) -> admin or member, or None for someone who is not in the chat.
type Standing = Callable[[str, str], Awaitable[MemberRole | None]]
# (chat, person) -> the other id the chat knows the person by, if there is one.
type OtherId = Callable[[str, str], Awaitable[str | None]]


class RoleUnavailableError(Exception):
    """Raised when the platform can't say who the person is in the chat now."""


class LiveRoles:
    """The role a panel session has now, asked to its platform (ADR 0014)."""

    # A person waits on it, so it gives up before the 30 s of a WhatsApp RPC.
    TIMEOUT_SECONDS: ClassVar[float] = 10.0

    def __init__(self, admin: GroupAdminService) -> None:
        self._admin = admin
        self._standings: dict[str, Standing] = {}
        self._other_ids: dict[str, OtherId] = {}

    def register(
        self, platform: Platform, standing: Standing, other_id: OtherId | None = None
    ) -> None:
        self._standings[platform] = standing
        if other_id:
            self._other_ids[platform] = other_id

    async def of(self, session: MemberSession) -> MemberRole | None:
        platform, chat, person = session.platform, session.native_id, session.person
        ask = self._standings.get(platform)
        if ask is None:
            raise RoleUnavailableError(platform)
        standing = await self._ask(ask, session)
        if standing is None:
            return None
        data = CommandData(
            text='',
            jid=chat,
            sender_jid=person,
            is_group=True,
            platform=platform,
            is_admin=standing is MemberRole.ADMIN,
        )
        return await self._admin.role(data, None)

    async def other_id(self, session: MemberSession) -> str | None:
        ask = self._other_ids.get(session.platform)
        return await self._ask(ask, session) if ask else None

    async def _ask[T](self, ask: Callable[[str, str], Awaitable[T]], session: MemberSession) -> T:
        platform = session.platform
        try:
            async with asyncio.timeout(self.TIMEOUT_SECONDS):
                return await ask(session.native_id, session.person)
        except Exception as error:
            # Whatever broke, nobody confirmed who the person is, so nobody gets a role.
            logger.warning(
                'live_role_unavailable', platform=platform, error_type=type(error).__name__
            )
            raise RoleUnavailableError(platform) from error
