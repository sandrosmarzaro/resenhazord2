from dataclasses import dataclass

from bot.data.info.flags import ALWAYS_ON
from bot.domain.constants import AGENT_FLAG, WEB_CHAT_FLAG
from bot.domain.models.command.config import CommandScope
from bot.domain.shared.command_registry import CommandRegistry


@dataclass(frozen=True)
class Switchable:
    name: str
    description: str


class SwitchableCommands:
    """What a bot-wide flag may turn off: the agent, the chat on the home and most commands."""

    def __init__(self, registry: CommandRegistry) -> None:
        self._registry = registry

    def all(self) -> list[Switchable]:
        commands = [
            Switchable(command.config.name, command.menu_description)
            for command in self._registry.get_all()
            if command.config.scope is not CommandScope.DISABLED
            and command.config.name not in ALWAYS_ON
        ]
        agent = Switchable(AGENT_FLAG, 'Responde quem fala com o bot sem usar um comando.')
        web_chat = Switchable(WEB_CHAT_FLAG, 'Deixa testar uns comandos na página inicial.')
        return [agent, web_chat, *sorted(commands, key=lambda command: command.name)]

    def has(self, name: str) -> bool:
        return any(switchable.name == name for switchable in self.all())
