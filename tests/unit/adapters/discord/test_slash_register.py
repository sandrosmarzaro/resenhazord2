from typing import cast

import discord
import pytest
from discord import app_commands

from bot.adapters.discord.handler import DiscordInteractionHandler
from bot.adapters.discord.slash_register import DiscordSlashRegistrar
from bot.domain.models.command.config import ArgType, CommandConfig, OptionDef, Platform


def registered_tree(mocker, commands, handler=None) -> app_commands.CommandTree:
    tree = app_commands.CommandTree(discord.Client(intents=discord.Intents.none()))
    registry = mocker.Mock(commands=commands)
    DiscordSlashRegistrar(tree, handler or mocker.Mock(), registry).register_all()
    return tree


class TestRegisterAll:
    def test_skips_non_discord_platforms(self, mocker, fake_command):
        commands = [
            fake_command(CommandConfig(name='d20', platforms=[Platform.DISCORD])),
            fake_command(CommandConfig(name='sticker', platforms=[Platform.WHATSAPP])),
            fake_command(CommandConfig(name='jackpot', platforms=[Platform.DISCORD])),
        ]
        tree = registered_tree(mocker, commands)

        names = [cmd.name for cmd in tree.get_commands()]
        assert names == ['d20', 'jackpot']

    def test_aliases_get_no_command_of_their_own(self, mocker, fake_command):
        cmd = fake_command(
            CommandConfig(name='anime', aliases=['manga'], platforms=[Platform.DISCORD])
        )
        tree = registered_tree(mocker, [cmd])

        names = [c.name for c in tree.get_commands()]
        assert names == ['anime']

    def test_options_with_values_become_choices(self, mocker, fake_command):
        cmd = fake_command(
            CommandConfig(
                name='stic',
                options=[OptionDef(name='type', values=['crop', 'full'])],
                platforms=[Platform.DISCORD],
            )
        )
        tree = registered_tree(mocker, [cmd])

        registered = tree.get_commands()
        slash = cast('app_commands.Command', registered[0])
        type_param = slash._params.get('type')
        assert type_param is not None
        choice_values = [c.value for c in type_param.choices]
        assert choice_values == ['crop', 'full']

    def test_commands_registered_globally(self, mocker, fake_command):
        cmd = fake_command(CommandConfig(name='d20', platforms=[Platform.DISCORD]))
        tree = registered_tree(mocker, [cmd])

        registered = tree.get_commands()
        assert len(registered) == 1
        assert registered[0].name == 'd20'


class TestMakeCallback:
    @pytest.mark.anyio
    async def test_callback_invokes_handler(self, mocker, fake_command):
        cmd = fake_command(CommandConfig(name='d20', platforms=[Platform.DISCORD]))
        handler = mocker.create_autospec(DiscordInteractionHandler, instance=True)
        tree = registered_tree(mocker, [cmd], handler)
        interaction = mocker.MagicMock()

        slash = cast('app_commands.Command', tree.get_commands()[0])
        await slash.callback(interaction)

        [answered] = handler.handle.await_args_list
        assert answered.args[1] is interaction


class TestDuplicateCommand:
    def test_duplicate_name_skipped(self, mocker, fake_command):
        commands = [
            fake_command(CommandConfig(name='d20', platforms=[Platform.DISCORD])),
            fake_command(CommandConfig(name='D20', platforms=[Platform.DISCORD])),
        ]
        tree = registered_tree(mocker, commands)

        names = [c.name for c in tree.get_commands()]
        assert names.count('d20') == 1


class TestConfigureOptions:
    def test_option_without_values_no_choices(self, mocker, fake_command):
        cmd = fake_command(
            CommandConfig(
                name='test',
                options=[OptionDef(name='type', pattern=r'\d+')],
                platforms=[Platform.DISCORD],
            )
        )
        tree = registered_tree(mocker, [cmd])

        registered = tree.get_commands()
        slash = cast('app_commands.Command', registered[0])
        type_param = slash._params.get('type')
        assert type_param is not None

    def test_option_with_description(self, mocker, fake_command):
        cmd = fake_command(
            CommandConfig(
                name='test',
                options=[OptionDef(name='type', values=['a', 'b'], description='Pick one')],
                platforms=[Platform.DISCORD],
            )
        )
        tree = registered_tree(mocker, [cmd])

        registered = tree.get_commands()
        slash = cast('app_commands.Command', registered[0])
        type_param = slash._params.get('type')
        assert type_param is not None
        assert type_param.description == 'Pick one'

    def test_args_label_set_on_args_param(self, mocker, fake_command):
        cmd = fake_command(
            CommandConfig(
                name='test',
                args=ArgType.OPTIONAL,
                args_label='Search query',
                platforms=[Platform.DISCORD],
            )
        )
        tree = registered_tree(mocker, [cmd])

        registered = tree.get_commands()
        slash = cast('app_commands.Command', registered[0])
        args_param = slash._params.get('args')
        assert args_param is not None
        assert args_param.description == 'Search query'
