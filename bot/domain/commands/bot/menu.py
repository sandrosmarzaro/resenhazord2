from typing import ClassVar

from bot.data.bot.menu_messages import (
    ALEATORIA_SUBHEADER,
    CATEGORY_HEADERS,
    CATEGORY_ORDER,
    MENU_BIBLIA,
    MENU_GRUPO,
)
from bot.data.bot.site import SITE_URL
from bot.data.bot.web_chat import WEB, WEB_COMMANDS
from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import (
    ArgType,
    Category,
    CommandConfig,
    Flag,
    OptionDef,
    ParsedCommand,
    Platform,
)
from bot.domain.models.contents.message import BotMessage
from bot.domain.shared.command_registry import CommandRegistry
from bot.domain.shared.text import strip_accents


class MenuCommand(Command):
    SECTION_MENUS: ClassVar[frozendict[str, str]] = frozendict(
        {
            'grupo': MENU_GRUPO,
            'bíblia': MENU_BIBLIA,
        }
    )

    # Every media command takes them, so the whole menu explains them once, at the top.
    COMMON_FLAGS: ClassVar[frozenset[str]] = frozenset({Flag.DM, Flag.SHOW, Flag.STATUS})

    def __init__(self, registry: CommandRegistry) -> None:
        super().__init__()
        self._registry = registry

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='menu',
            options=[OptionDef(name='section', values=['grupo', 'bíblia'])],
            args=ArgType.OPTIONAL,
            args_label='comando',
            flags=[Flag.DM],
            category=Category.OTHER,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Exibe o menu de comandos, ou só o comando que você pedir.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        section = parsed.options.get('section')
        if section and section in self.SECTION_MENUS:
            return [Reply.to(data).text(self.SECTION_MENUS[section])]
        if name := parsed.rest.lstrip(', '):
            return [Reply.to(data).text(self._describe(name, data.platform))]
        return [Reply.to(data).text(self._build_menu(data.platform))]

    def _describe(self, name: str, platform: str | None) -> str:
        command = next((one for one in self._listed(platform) if self._answers_to(one, name)), None)
        if command is None:
            return f'Não conheço o comando *,{name}* 🤔\nManda *,menu* pra ver todos.'
        hidden = frozenset() if self._takes_flags(platform) else self.COMMON_FLAGS
        return self._format_entry(command, hidden)

    @staticmethod
    def _takes_flags(platform: str | None) -> bool:
        # Only WhatsApp has the common flags.
        return platform in {None, Platform.WHATSAPP}

    @staticmethod
    def _answers_to(command: Command, name: str) -> bool:
        names = (command.config.name, *command.config.aliases)
        return strip_accents(name.casefold()) in {strip_accents(one.casefold()) for one in names}

    def _listed(self, platform: str | None) -> list[Command]:
        return [
            command
            for command in self._registry.get_all()
            if command.config.category and self._runs_on(command.config, platform)
        ]

    @staticmethod
    def _runs_on(config: CommandConfig, platform: str | None) -> bool:
        if platform == WEB:
            return config.name in WEB_COMMANDS
        return not platform or Platform.supports(config.platforms, platform)

    def _build_menu(self, platform: str | None = None) -> str:
        grouped: dict[str | None, list[Command]] = {}

        for cmd in self._listed(platform):
            grouped.setdefault(cmd.config.category, []).append(cmd)

        # At the top, because Discord cuts a long menu at the end.
        sections: list[str] = [f'\t\t\t📝 *MENU DE COMANDOS* 📝\n🔗 {SITE_URL}']

        for category in CATEGORY_ORDER:
            cmds = grouped.get(category)
            if not cmds:
                continue

            header = CATEGORY_HEADERS[category]
            if category == Category.RANDOM and self._takes_flags(platform):
                header += ALEATORIA_SUBHEADER

            entries = [self._format_entry(cmd, self.COMMON_FLAGS) for cmd in cmds]
            sections.append(f'{header}\n\n{"\n\n".join(entries)}')

        return '\n\n'.join(sections)

    @staticmethod
    def _format_entry(cmd: Command, hidden_flags: frozenset[str]) -> str:
        names = [cmd.config.name, *cmd.config.aliases]
        names_formatted = ' ou '.join(f'*,{n}*' for n in names)
        options = MenuCommand._format_options(cmd.config, hidden_flags)
        return f'- {names_formatted}{options}\n> {cmd.menu_description}'

    @staticmethod
    def _format_options(config: CommandConfig, hidden_flags: frozenset[str]) -> str:
        parts: list[str] = [f'[{" | ".join(opt.values)}]' for opt in config.options if opt.values]
        parts.extend(f'+{f}' for f in config.flags if f not in hidden_flags)

        label = config.args_label or 'texto'
        if config.args == ArgType.REQUIRED:
            parts.append(f'<{label}>')
        elif config.args == ArgType.OPTIONAL:
            parts.append(f'[{label}]')

        return f' {" ".join(parts)}' if parts else ''
