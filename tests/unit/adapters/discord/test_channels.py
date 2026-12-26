import discord
import pytest

from bot.adapters.discord.channels import channels, leave_guild


def _channel(mocker, channel_id, name, guild, *, writable=True):
    channel = mocker.Mock(id=channel_id, guild=guild)
    channel.name = name
    channel.permissions_for.return_value = discord.Permissions(send_messages=writable)
    return channel


@pytest.fixture
def server(mocker):
    server = mocker.Mock(id=7, leave=mocker.AsyncMock(), system_channel=None)
    server.name = 'Resenha'
    server.text_channels = [
        _channel(mocker, 10, 'regras', server, writable=False),
        _channel(mocker, 11, 'geral', server),
        _channel(mocker, 12, 'bot', server),
    ]
    return server


@pytest.fixture
def client(mocker, server):
    refused = mocker.Mock(status=403, reason='Forbidden')
    found = {channel.id: channel for channel in server.text_channels}
    found[20] = mocker.Mock(spec=discord.DMChannel)

    async def fetch_channel(channel_id):
        if channel_id not in found:
            raise discord.Forbidden(refused, 'Missing Access')
        return found[channel_id]

    return mocker.Mock(
        guilds=[server], wait_until_ready=mocker.AsyncMock(), fetch_channel=fetch_channel
    )


@pytest.mark.anyio
async def test_keeps_the_known_channels_still_open_to_the_bot(client):
    assert await channels(client, ['12', '20', '99']) == {'12': 'Resenha #bot'}


@pytest.mark.anyio
async def test_a_server_without_any_gets_the_one_the_bot_writes_in(client):
    assert await channels(client, []) == {'11': 'Resenha #geral'}


@pytest.mark.anyio
async def test_a_server_where_the_bot_can_not_write_is_left_out(client, server):
    server.text_channels = server.text_channels[:1]

    assert await channels(client, []) == {}


@pytest.mark.anyio
async def test_leaves_the_whole_server(client, server):
    await leave_guild(client, '12')

    server.leave.assert_awaited_once_with()


@pytest.mark.anyio
async def test_a_private_chat_has_no_server_to_leave(client, server):
    await leave_guild(client, '20')

    server.leave.assert_not_awaited()
