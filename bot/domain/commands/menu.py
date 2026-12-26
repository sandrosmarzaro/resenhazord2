from typing import ClassVar

from bot.application.command_registry import CommandRegistry
from bot.data.menu_messages import (
    ALEATORIA_SUBHEADER,
    CATEGORY_HEADERS,
    CATEGORY_ORDER,
    MENU_BIBLIA,
    MENU_GRUPO,
)
from bot.data.site import SITE_URL
from bot.domain.builders.reply import Reply
from bot.domain.commands.base import (
    ArgType,
    Category,
    Command,
    CommandConfig,
    Flag,
    OptionDef,
    ParsedCommand,
    Platform,
)
from bot.domain.models.command_data import CommandData
from bot.domain.models.message import BotMessage


class MenuCommand(Command):
    SECTION_MENUS: ClassVar[frozendict[str, str]] = frozendict(
        {
            'grupo': MENU_GRUPO,
            'bíblia': MENU_BIBLIA,
        }
    )

    def __init__(self, registry: CommandRegistry) -> None:
        super().__init__()
        self._registry = registry

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='menu',
            options=[OptionDef(name='section', values=['grupo', 'bíblia'])],
            flags=[Flag.DM],
            category=Category.OTHER,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Exibe o menu de comandos.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        section = parsed.options.get('section')
        if section and section in self.SECTION_MENUS:
            return [Reply.to(data).text(self.SECTION_MENUS[section])]
        return [Reply.to(data).text(self._build_menu(data.platform))]

    def _build_menu(self, platform: str | None = None) -> str:
        commands = self._registry.get_all()
        grouped: dict[str, list[Command]] = {}

        for cmd in commands:
            category = cmd.config.category
            if not category:
                continue
            if platform and not Platform.supports(cmd.config.platforms, platform):
                continue
            grouped.setdefault(category, []).append(cmd)

        # At the top, because Discord cuts a long menu at the end.
        sections: list[str] = [f'\t\t\t📝 *MENU DE COMANDOS* 📝\n🔗 {SITE_URL}']

        for category in CATEGORY_ORDER:
            cmds = grouped.get(category)
            if not cmds:
                continue

            header = CATEGORY_HEADERS[category]
            if category == Category.RANDOM:
                header += ALEATORIA_SUBHEADER

            entries = [self._format_entry(cmd) for cmd in cmds]
            sections.append(f'{header}\n\n{"\n\n".join(entries)}')

        return '\n\n'.join(sections)

    @staticmethod
    def _format_entry(cmd: Command) -> str:
        names = [cmd.config.name, *cmd.config.aliases]
        names_formatted = ' ou '.join(f'*,{n}*' for n in names)
        options = MenuCommand._format_options(cmd.config)
        return f'- {names_formatted}{options}\n> {cmd.menu_description}'

    @staticmethod
    def _format_options(config: CommandConfig) -> str:
        parts: list[str] = [f'[{" | ".join(opt.values)}]' for opt in config.options if opt.values]
        parts.extend(f'+{f}' for f in config.flags if f not in {Flag.DM, Flag.SHOW, Flag.STATUS})

        label = config.args_label or 'texto'
        if config.args == ArgType.REQUIRED:
            parts.append(f'<{label}>')
        elif config.args == ArgType.OPTIONAL:
            parts.append(f'[{label}]')

        return f' {" ".join(parts)}' if parts else ''
