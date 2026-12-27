import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from typing import ClassVar

import structlog

from bot.application.chats.config_service import ConfigService
from bot.application.chats.group_names import GroupNames
from bot.application.chats.live_roles import LiveRoles, RoleUnavailableError
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.people.member_session import MemberRole, MemberSession

logger = structlog.get_logger()

# platform -> the names of the groups the bot is in, by their ids.
type KnownGroups = Callable[[str], Awaitable[dict[str, str]]]


@dataclass(frozen=True)
class MemberGroup:
    chat: str
    name: str
    role: MemberRole


class MemberGroups:
    """The groups a person shares with the bot, checked with the platform (ADR 0014)."""

    # The list waits for the slowest group, so one the bot has left can't hold it for long.
    TIMEOUT_SECONDS: ClassVar[float] = 5.0
    # A platform limits who asks too much at once.
    AT_ONCE: ClassVar[int] = 10

    def __init__(
        self, known: KnownGroups, roles: LiveRoles, names: GroupNames, config: ConfigService
    ) -> None:
        self._known = known
        self._roles = roles
        self._names = names
        self._config = config

    async def of(self, session: MemberSession) -> list[MemberGroup]:
        names = await self._known(session.platform)
        known = [session.at(native_id) for native_id in names]
        slots = asyncio.Semaphore(self.AT_ONCE)
        found = await asyncio.gather(*(self._listed(candidate, slots) for candidate in known))
        shared = [entered for entered in found if entered]
        # One the import hasn't named yet.
        unnamed = [one.native_id for one in shared if not names[one.native_id]]
        names |= await self._names.of(session.platform, unnamed)
        groups = [MemberGroup(one.chat, names[one.native_id], one.role) for one in shared]
        return sorted(groups, key=lambda group: (not group.name, group.name.casefold()))

    async def enter(self, session: MemberSession, chat: str) -> MemberSession | None:
        """The session in another group, or None if the person can't open it.

        Raises RoleUnavailableError while the platform can't say.
        """
        known = [session.at(native_id) for native_id in await self._known(session.platform)]
        # Only a group: a platform may also answer for someone's private chat.
        chosen = next((candidate for candidate in known if candidate.chat == chat), None)
        entered = await self._entered(chosen) if chosen else None
        return await self.named(entered) if entered else None

    def ignores(self, session: MemberSession) -> bool:
        """Whether the bot ignores this person, or their group, everywhere."""
        return self._config.switches.current.ignores(self._sender(session))

    async def named(self, session: MemberSession) -> MemberSession:
        if not session.native_id:
            return session
        names = await self._names.of(session.platform, [session.native_id])
        return replace(session, name=names.get(session.native_id, ''))

    async def _listed(
        self, session: MemberSession, slots: asyncio.Semaphore
    ) -> MemberSession | None:
        try:
            async with slots, asyncio.timeout(self.TIMEOUT_SECONDS):
                return await self._entered(session)
        except (TimeoutError, RoleUnavailableError) as error:
            logger.warning('member_group_skipped', error_type=type(error).__name__)
            return None

    async def _entered(self, session: MemberSession) -> MemberSession | None:
        role = await self._roles.of(session)
        if role is None:
            return None
        # In the chat a blocked member gets no answer, not even to ,login. The block may be
        # stored under either of the ids WhatsApp gives a person.
        person = self._sender(session, await self._roles.other_id(session))
        if await self._config.is_blocked(person):
            return None
        return replace(session, role=role)

    @staticmethod
    def _sender(session: MemberSession, other_id: str | None = None) -> CommandData:
        return CommandData(
            text='',
            jid=session.native_id,
            sender_jid=session.person,
            participant=other_id,
            is_group=True,
            platform=session.platform,
        )
