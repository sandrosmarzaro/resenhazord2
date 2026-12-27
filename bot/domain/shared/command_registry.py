import re
from collections.abc import Callable

from bot.domain.commands.base import Command, EndListener
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import CommandConfig
from bot.domain.parsers.command_parser_regex import CommandParserRegex
from bot.ports.platform.whatsapp_port import WhatsAppPort


class DuplicateNameError(ValueError):
    """Raised when two commands answer to the same name."""


class CommandRegistry:
    def __init__(self) -> None:
        self._commands: list[Command] = []
        self._by_name: dict[str, Command] = {}
        self._names: re.Pattern[str] | None = None
        self._spellings: dict[str, Command] = {}

    def register(self, command: Command) -> None:
        names = dict.fromkeys(map(str.lower, command.config.names), command)
        if taken := names.keys() & self._by_name.keys():
            raise DuplicateNameError(', '.join(sorted(taken)))
        self._by_name |= names
        self._commands.append(command)
        self._names = None
        self._spellings.clear()

    def set_whatsapp(self, whatsapp: WhatsAppPort) -> None:
        """Inject the WhatsApp port into all commands after WebSocket connects."""
        for cmd in self._commands:
            cmd._whatsapp = whatsapp

    def on_success(self, listener: Callable[[CommandConfig, CommandData], None]) -> None:
        for command in self._commands:
            command._on_success = listener

    def on_end(self, listener: EndListener) -> None:
        for command in self._commands:
            command._on_end.append(listener)

    def get_strategy(self, text: str) -> Command | None:
        if not self._by_name:
            return None
        if self._names is None:
            self._names = self._compile_names()
        match = self._names.prefixmatch(text)
        return self._spelled(match[1].lower()) if match else None

    def get_by_name(self, name: str) -> Command | None:
        return self._by_name.get(name.lower())

    def get_all(self) -> list[Command]:
        return list(self._commands)

    def _compile_names(self) -> re.Pattern[str]:
        names = sorted(self._by_name, key=len, reverse=True)
        patterns = '|'.join(map(CommandParserRegex.name_pattern, names))
        return re.compile(rf'(?:\s*,\s*)?({patterns})', re.IGNORECASE)

    # A name also answers without its accents or spaces: "audio", "rule34".
    def _spelled(self, name: str) -> Command:
        if name not in self._spellings:
            self._spellings[name] = self._by_name.get(name) or next(
                command
                for known, command in self._by_name.items()
                if re.fullmatch(CommandParserRegex.name_pattern(known), name, re.IGNORECASE)
            )
        return self._spellings[name]
