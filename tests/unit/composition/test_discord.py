import pytest

from bot.application.chats.people import People
from bot.composition import discord
from bot.composition.runtime import Runtime
from bot.domain.models.command.config import Platform


class TestConnectDiscord:
    @pytest.mark.anyio
    async def test_registers_commands_logs_in_and_hands_back_its_stop(self, settings, mocker):
        mocker.patch.object(settings, 'discord_token', 'token')
        mocker.patch.object(settings, 'discord_server_guild_id', '123')
        discord_bot = mocker.patch.object(discord, 'DiscordBot')
        discord_bot.return_value.start = mocker.AsyncMock()

        core = mocker.Mock()

        chats = mocker.Mock()
        runtime = Runtime(core, People(), chats, mocker.Mock())

        shutdown = await discord.connect_discord(settings, runtime)

        discord_bot.assert_called_once_with('123', core, chats)
        discord_bot.return_value.register_commands.assert_called_once_with()
        discord_bot.return_value.start.assert_awaited_once_with('token')
        assert shutdown == discord_bot.return_value.stop
        core.roles.register.assert_called_once_with(
            Platform.DISCORD, discord_bot.return_value.standing
        )
        core.group_names.register.assert_called_once_with(
            Platform.DISCORD, discord_bot.return_value.group_name
        )
        chats.register.assert_called_once_with(
            Platform.DISCORD, discord_bot.return_value.channels, discord_bot.return_value.leave
        )
