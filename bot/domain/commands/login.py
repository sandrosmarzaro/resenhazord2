import time
from collections.abc import Callable
from typing import ClassVar

from bot.domain.commands.base import (
    Category,
    Command,
    CommandConfig,
    CommandScope,
    ParsedCommand,
    Platform,
)
from bot.domain.dev_key import DevKey
from bot.domain.models.command_data import CommandData
from bot.domain.models.member_session import MemberSession
from bot.domain.models.message import BotMessage, TextContent
from bot.domain.services.group_admin import GroupAdminService
from bot.infrastructure.login_links import LoginLinks


class LoginCommand(Command):
    _REPLY: ClassVar[str] = (
        '🔑 *Painel do grupo*\n{link}\n\n'
        '> Vale por 5 minutos e só uma vez. Não encaminha: quem abrir entra como você.'
    )

    def __init__(
        self,
        admin: GroupAdminService,
        links: LoginLinks,
        origin: str,
        clock: Callable[[], float] = time.time,
    ) -> None:
        super().__init__()
        self._admin = admin
        self._links = links
        self._origin = origin
        self._clock = clock

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='login',
            # Anyone may run it. The scope keeps ,config from turning it off, which would
            # lock the admins' own panel, and has Telegram look up who is an admin.
            scope=CommandScope.ADMIN,
            group_only=True,
            private=True,
            category=Category.GROUP,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Receba no privado um link para abrir o painel deste grupo.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        session = MemberSession(
            sub=DevKey.of(data),
            chat=f'{data.platform}:{data.jid}',
            role=await self._admin.role(data, self._whatsapp),
            login_at=int(self._clock()),
        )
        token = await self._links.create(session)
        text = self._REPLY.format(link=f'{self._origin}/login#t={token}')
        person = data.participant or data.sender_jid
        return [BotMessage(person, TextContent(text=text), expiration=data.expiration)]
