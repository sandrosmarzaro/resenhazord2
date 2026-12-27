import time
from collections.abc import Callable
from typing import ClassVar

from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import (
    Category,
    CommandConfig,
    CommandScope,
    ParsedCommand,
    Platform,
)
from bot.domain.models.contents.message import BotMessage, TextContent
from bot.domain.models.people.member_session import MemberRole, MemberSession
from bot.domain.services.group.group_admin import GroupAdminService
from bot.domain.shared.dev_key import DevKey
from bot.ports.storage.login_links_port import LoginLinksPort


class LoginCommand(Command):
    _REPLY: ClassVar[str] = (
        '🔑 *Painel dos grupos*\n{link}\n\n'
        '> Vale por 5 minutos e só uma vez. Não encaminha: quem abrir entra como você.'
    )

    def __init__(
        self,
        admin: GroupAdminService,
        links: LoginLinksPort,
        web_origin: str,
        clock: Callable[[], float] = time.time,
    ) -> None:
        super().__init__()
        self._admin = admin
        self._links = links
        self._origin = web_origin
        self._clock = clock

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='login',
            # Anyone may run it. The scope keeps ,config from turning it off, which would
            # lock the admins' own panel, and has Telegram look up who is an admin.
            scope=CommandScope.ADMIN,
            private=True,
            category=Category.GROUP,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Receba no privado um link para o painel dos seus grupos com o bot.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        # In private there is no group yet: the panel lists them, and checks the role in each.
        role = MemberRole.MEMBER
        if data.is_group:
            role = await self._admin.role(data, self._whatsapp)
        session = MemberSession(
            sub=DevKey.of(data),
            chat=f'{data.platform}:{data.jid if data.is_group else ""}',
            role=role,
            login_at=int(self._clock()),
        )
        token = await self._links.create(session)
        text = self._REPLY.format(link=f'{self._origin}/login#t={token}')
        person = data.participant or data.sender_jid
        return [BotMessage(person, TextContent(text=text), expiration=data.expiration)]
