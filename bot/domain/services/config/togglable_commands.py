from bot.data.bot.config_defaults import NSFW_SUBTYPE, SUBTYPE_CATEGORIES, TOGGLABLE_SCOPES
from bot.domain.commands.base import Command
from bot.domain.models.command.config import CommandScope, Platform
from bot.domain.shared.command_registry import CommandRegistry


class TogglableCommands:
    """The commands a chat may turn on and off, for ,config and the panel alike."""

    def __init__(self, registry: CommandRegistry) -> None:
        self._registry = registry

    def on(self, platform: str) -> list[Command]:
        return [
            command
            for command in self._all()
            if Platform.supports(command.config.platforms, platform)
        ]

    def resolve(self, token: str) -> list[str]:
        """The command that has this name or alias, or every command of this type."""
        token = token.lower()
        if token == NSFW_SUBTYPE:
            return [c.config.name for c in self._all() if c.config.scope == CommandScope.NSFW]
        category = SUBTYPE_CATEGORIES.get(token)
        if category is not None:
            return [c.config.name for c in self._all() if c.config.category == category]
        name = self.name_of(token)
        return [name] if name else []

    def name_of(self, token: str) -> str | None:
        command = self._registry.get_by_name(token)
        if command is None or command.config.scope not in TOGGLABLE_SCOPES:
            return None
        return command.config.name

    def _all(self) -> list[Command]:
        return [c for c in self._registry.get_all() if c.config.scope in TOGGLABLE_SCOPES]
