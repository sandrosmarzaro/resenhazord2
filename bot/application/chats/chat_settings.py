from dataclasses import dataclass

from bot.application.chats.config_service import is_on
from bot.domain.models.chats.chat_config import ChatConfig, ChatKey
from bot.domain.models.command.config import Category, CommandScope
from bot.domain.models.people.blocked_member import BlockedMember
from bot.domain.services.config.togglable_commands import TogglableCommands
from bot.ports.storage.config_store_port import ConfigStorePort


class UnknownCommandError(Exception):
    """Raised for a name that isn't a command the chat may turn on and off."""


@dataclass(frozen=True)
class CommandState:
    name: str
    description: str
    category: Category
    nsfw: bool
    enabled: bool
    # Set in this chat, instead of following its policy.
    overridden: bool


class ChatSettings:
    """What the panel reads and changes in one chat's configuration."""

    def __init__(self, store: ConfigStorePort, commands: TogglableCommands) -> None:
        self.store = store
        self._commands = commands

    async def read(self, key: ChatKey) -> tuple[ChatConfig, list[CommandState]]:
        config = await self.store.load(key.platform, key.native_id)
        states = [
            CommandState(
                name=command.config.name,
                description=command.menu_description,
                category=command.config.category or Category.OTHER,
                nsfw=command.config.scope is CommandScope.NSFW,
                enabled=is_on(config, command.config),
                overridden=config.override_for(command.config.name) is not None,
            )
            for command in self._commands.on(key.platform)
        ]
        return config, sorted(states, key=lambda state: state.name)

    async def toggle(self, key: ChatKey, command: str, *, enabled: bool | None) -> None:
        name = self._commands.name_of(command)
        if name is None:
            raise UnknownCommandError(command)
        if enabled is None:
            await self.store.clear_override(key, name)
            return
        await self.store.set_override(key, name, enabled=enabled)

    async def unblock(self, key: ChatKey, member: str) -> None:
        await self.store.unblock_members(key, [BlockedMember(key=member)])
