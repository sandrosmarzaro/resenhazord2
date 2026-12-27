import time

import discord
import pytest
from discord import app_commands

from bot.adapters.discord.slash_register import DiscordSlashRegistrar
from bot.adapters.telegram.bot import TelegramBot
from bot.composition.container import Container
from bot.domain.commands.base import Command
from bot.domain.commands.bot.menu import MenuCommand
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import Category, CommandConfig, ParsedCommand, Platform
from bot.domain.models.contents.message import BotMessage
from bot.domain.shared.command_registry import CommandRegistry
from bot.ports.outside.http_port import HttpPort
from tests.factories.command_data import PrivateCommandDataFactory

COMMANDS = 1000
PLATFORM_LIMIT = 100


def _command_class(number: int) -> type[Command]:
    class Grown(Command):
        def __init__(self, http: HttpPort) -> None:
            super().__init__()
            self.http = http

        @property
        def config(self) -> CommandConfig:
            return CommandConfig(
                name=f'comando{number}',
                aliases=[f'apelido {number}'],
                category=Category.OTHER,
                platforms=[Platform.ALL],
            )

        @property
        def menu_description(self) -> str:
            return f'Faz a coisa de número {number}.'

        async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
            return []

    return Grown


@pytest.fixture
def registry(mocker) -> CommandRegistry:
    registry = CommandRegistry()
    container = Container({HttpPort: mocker.Mock(), CommandRegistry: registry}, {})
    for command in (MenuCommand, *map(_command_class, range(COMMANDS))):
        registry.register(container.build(command))
    return registry


class TestRegistry:
    def test_every_command_is_found_by_its_name_and_alias(self, registry):
        found = [
            (registry.get_strategy(f',comando{n} oi'), registry.get_strategy(f',APELIDO{n}'))
            for n in range(COMMANDS)
        ]

        names = [(one and one.config.name, other and other.config.name) for one, other in found]
        assert names == [(f'comando{n}', f'comando{n}') for n in range(COMMANDS)]

    # A lookup takes about 20 us, so only a change of its cost gets near the limit.
    def test_a_lookup_costs_far_less_than_a_message(self, registry):
        registry.get_strategy(',menu')
        start = time.process_time()

        for _ in range(COMMANDS):
            registry.get_strategy(f',comando{COMMANDS - 1}')
            registry.get_strategy('bom dia, pessoal')

        assert (time.process_time() - start) / COMMANDS < 0.001


class TestMenu:
    @pytest.mark.anyio
    async def test_lists_every_command(self, registry):
        menu = registry.get_by_name('menu')

        [message] = await menu.run(PrivateCommandDataFactory.build(text=',menu'))

        assert message.content.text.count('- *,comando') == COMMANDS


class TestPlatforms:
    def test_discord_starts_with_the_commands_that_fit(self, registry, mocker):
        tree = app_commands.CommandTree(discord.Client(intents=discord.Intents.none()))

        DiscordSlashRegistrar(tree, mocker.Mock(), registry).register_all()

        names = [command.name for command in tree.get_commands()]
        assert names == ['menu', *(f'comando{n}' for n in range(PLATFORM_LIMIT - 1))]

    @pytest.mark.anyio
    async def test_telegram_lists_the_commands_that_fit(self, registry, mocker):
        mocker.patch('bot.adapters.telegram.bot.Application.builder')
        core = mocker.Mock(registry=registry)
        bot = TelegramBot('token', 'resenhazord_bot', core, mocker.Mock())
        bot._app = mocker.Mock(bot=mocker.AsyncMock())

        await bot._publish_command_menu()

        [published] = bot._app.bot.set_my_commands.await_args.args
        assert len(published) == PLATFORM_LIMIT
