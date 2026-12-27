import discord
import pytest

from bot.adapters.discord.nsfw_channel import nsfw_channel_rejection
from bot.domain.models.command.config import CommandScope, Platform
from tests.unit.adapters.telegram.conftest import FakeCommand


@pytest.fixture
def channel(mocker):
    def _build(kind, *, nsfw=False):
        channel = mocker.Mock(spec=kind)
        if hasattr(kind, 'is_nsfw'):
            channel.is_nsfw.return_value = nsfw
        return channel

    return _build


def _command(scope: CommandScope) -> FakeCommand:
    return FakeCommand('cmd', platforms=[Platform.DISCORD], scope=scope)


class TestNsfwChannelRejection:
    @pytest.mark.parametrize(
        'kind', [discord.TextChannel, discord.Thread, discord.PartialMessageable]
    )
    def test_an_nsfw_command_is_refused_unless_the_channel_is_nsfw(self, channel, kind):
        assert 'NSFW' in nsfw_channel_rejection(_command(CommandScope.NSFW), channel(kind))

    @pytest.mark.parametrize('kind', [discord.TextChannel, discord.Thread])
    def test_an_nsfw_channel_allows_it(self, channel, kind):
        chosen = channel(kind, nsfw=True)

        assert nsfw_channel_rejection(_command(CommandScope.NSFW), chosen) is None

    @pytest.mark.parametrize('kind', [discord.DMChannel, discord.GroupChannel])
    def test_a_private_chat_allows_it(self, channel, kind):
        assert nsfw_channel_rejection(_command(CommandScope.NSFW), channel(kind)) is None

    def test_other_commands_run_anywhere(self, channel):
        chosen = channel(discord.TextChannel)

        assert nsfw_channel_rejection(_command(CommandScope.PUBLIC), chosen) is None
