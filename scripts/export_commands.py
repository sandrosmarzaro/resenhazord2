"""Print the commands the site has a page for, which web/ builds the pages from."""

import json

from bot.composition.commands import register_all_commands
from bot.data.bot.web_chat import WEB_COMMANDS
from bot.domain.commands.base import Command
from bot.domain.models.command.config import CommandScope
from bot.settings import Settings


def render() -> str:
    # The defaults alone, so this machine's environment does not change the list.
    registry = register_all_commands(Settings.model_construct()).registry
    shown = [
        _entry(command)
        for command in registry.get_all()
        if command.config.category
        and command.config.scope in {CommandScope.PUBLIC, CommandScope.ADMIN}
    ]
    shown.sort(key=lambda entry: entry['name'])
    return json.dumps(shown, indent=2, ensure_ascii=False) + '\n'


def _entry(command: Command) -> dict:
    config = command.config
    return {
        'name': config.name,
        'aliases': config.aliases,
        'category': config.category,
        'platforms': config.platforms,
        'group_only': config.group_only,
        'in_chat': config.name in WEB_COMMANDS,
    }


if __name__ == '__main__':
    print(render(), end='')
