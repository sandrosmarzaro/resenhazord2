from typing import ClassVar, NamedTuple

from bot.application.chats.config_service import ConfigService
from bot.application.commands.rejection_metrics import record_rejection
from bot.data.bot.flags import AGENT_FLAG
from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.constants import COMMAND_OFF_IN_CHAT
from bot.domain.models.chats.switches import Flag
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import CommandScope, Platform
from bot.domain.models.contents.message import BotMessage
from bot.domain.shared.dev_key import DevKey
from bot.ports.storage.dev_list_port import DevCheckPort


class Rejection(NamedTuple):
    reason: str
    # Empty when the sender gets no reply.
    text: str


class CommandGate:
    # A blocked member gets no reply at all, so a spammer has nothing to feed on.
    _BLOCKED: ClassVar[Rejection] = Rejection('blocked', '')
    _DISABLED: ClassVar[Rejection] = Rejection('disabled', 'Esse comando está desativado. 🚫')
    _DEV_ONLY: ClassVar[Rejection] = Rejection(
        'dev_only', 'Esse comando é apenas para desenvolvedores. 🛠️'
    )
    _OFF_HERE: ClassVar[Rejection] = Rejection('off_here', COMMAND_OFF_IN_CHAT)

    _COMMAND_OFF_TEXT: ClassVar[str] = 'Esse comando está desligado por enquanto. 🚧'
    _AGENT_OFF_TEXT: ClassVar[str] = 'A IA está desligada por enquanto. Os comandos funcionam. 🚧'
    _MAINTENANCE_TEXT: ClassVar[str] = 'Estou em manutenção e já volto. 🛠️'

    def __init__(self, dev_list: DevCheckPort, config: ConfigService, home: str = '') -> None:
        self._dev_list = dev_list
        self._config = config
        self._switches = config.switches
        self._home = home

    async def admit(
        self, command: Command, data: CommandData, repeat: int
    ) -> tuple[list[BotMessage] | None, int]:
        is_dev = await self._is_dev(command, data, repeat)
        rejection = await self._rejection(command, data, is_dev=is_dev)
        if rejection is not None:
            return [Reply.to(data).text(rejection)] if rejection else [], repeat
        if repeat > 1 and not is_dev:
            repeat = 1
        return None, repeat

    async def rejection_text(self, command: Command, data: CommandData) -> str | None:
        is_dev = await self._is_dev(command, data, 1)
        return await self._rejection(command, data, is_dev=is_dev)

    async def agent_rejection(self, data: CommandData) -> str | None:
        """What to answer to a text the agent must not map. Empty is no reply."""
        # Checked before the agent maps the text, so a refused one spends no tokens.
        rejection = await self._turned_away(data) or await self._agent_off(data)
        if rejection is None:
            return None
        record_rejection(rejection.reason, AGENT_FLAG, AGENT_FLAG)
        return rejection.text

    async def _rejection(self, command: Command, data: CommandData, *, is_dev: bool) -> str | None:
        rejection = await self._turned_away(data)
        rejection = rejection or await self._refused(command, data, is_dev=is_dev)
        if rejection is None:
            return None
        record_rejection(rejection.reason, command.config.name, command.config.scope)
        return rejection.text

    async def _turned_away(self, data: CommandData) -> Rejection | None:
        """Why this sender gets nothing from the bot now, whatever they asked."""
        if await self._is_blocked(data):
            return self._BLOCKED
        maintenance = self._switches.current.maintenance
        if not maintenance.enabled or await self._dev_list.is_dev(DevKey.of(data)):
            return None
        return await self._told_once(
            'maintenance', maintenance.message or self._MAINTENANCE_TEXT, data
        )

    async def _agent_off(self, data: CommandData) -> Rejection | None:
        flag = self._flag_off(AGENT_FLAG, data)
        if flag is None:
            return None
        return await self._told_once('flag_off', flag.reason or self._AGENT_OFF_TEXT, data)

    async def _refused(
        self, command: Command, data: CommandData, *, is_dev: bool
    ) -> Rejection | None:
        if flag := self._flag_off(command.config.name, data):
            return Rejection('flag_off', flag.reason or self._COMMAND_OFF_TEXT)
        scope = command.config.scope
        if scope == CommandScope.DISABLED:
            return self._DISABLED
        if scope == CommandScope.INTERNAL and not (self._home and data.jid == self._home):
            # No reply, so other groups don't learn that it exists.
            return Rejection('internal', '')
        if scope == CommandScope.DEV and not is_dev:
            return self._DEV_ONLY
        if not await self._config.is_enabled(data, command.config):
            return self._OFF_HERE
        return None

    def _flag_off(self, name: str, data: CommandData) -> Flag | None:
        return self._switches.current.off(name, data.platform or Platform.WHATSAPP)

    async def _told_once(self, reason: str, text: str, data: CommandData) -> Rejection:
        first = await self._config.notices.is_first(reason, data)
        return Rejection(reason, text if first else '')

    async def _is_blocked(self, data: CommandData) -> bool:
        # Devs are exempt, so one can always fix a misconfigured group.
        if not await self._config.is_blocked(data):
            return False
        return not await self._dev_list.is_dev(DevKey.of(data))

    async def _is_dev(self, command: Command, data: CommandData, repeat: int) -> bool:
        if command.config.scope != CommandScope.DEV and repeat == 1:
            return False
        return await self._dev_list.is_dev(DevKey.of(data))
