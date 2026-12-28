import aiohttp
import discord
import pytest

from bot.adapters.discord.announcements import DiscordAnnouncements
from bot.adapters.discord.channels import servers
from bot.domain.exceptions import ExternalServiceError
from bot.domain.models.chats.announcement import Attachment, Notice, PersonRefusedError

OI = Notice('Oi', '3EB0A')


def _channel(mocker, channel_id, server):
    channel = mocker.Mock(id=channel_id, guild=server)
    channel.send = mocker.AsyncMock(return_value=mocker.Mock(id=900 + channel_id, channel=channel))
    channel.permissions_for.return_value = discord.Permissions(send_messages=True)
    return channel


@pytest.fixture
def server(mocker):
    server = mocker.Mock(id=7)
    server.text_channels = [_channel(mocker, 11, server), _channel(mocker, 12, server)]
    server.system_channel = server.text_channels[0]
    return server


@pytest.fixture
def person(mocker):
    return mocker.Mock(
        send=mocker.AsyncMock(return_value=mocker.Mock(id=55, channel=mocker.Mock(id=5)))
    )


@pytest.fixture
def client(mocker, server, person):
    found = {channel.id: channel for channel in server.text_channels}
    found[20] = mocker.Mock(spec=discord.DMChannel)
    return mocker.Mock(
        wait_until_ready=mocker.AsyncMock(),
        get_channel=found.get,
        fetch_channel=mocker.AsyncMock(side_effect=found.get),
        get_guild={7: server}.get,
        fetch_user=mocker.AsyncMock(return_value=person),
    )


class TestServers:
    @pytest.mark.anyio
    async def test_tells_the_server_of_each_channel(self, client):
        found = await servers(client, ['11', '12', '20', '99'])

        assert found == {'11': '7', '12': '7'}


class TestAnnounce:
    @pytest.mark.anyio
    async def test_posts_in_the_welcome_channel_with_discord_bold(self, client, server):
        notice = Notice('*Novidade* @everyone', '3EB0A')

        assert await DiscordAnnouncements(client).to_group('12', notice) == '11/911'

        sent = server.system_channel.send.await_args.kwargs
        assert sent['content'] == '**Novidade** @everyone'
        assert sent['allowed_mentions'].to_dict() == {'parse': []}
        assert 'file' not in sent

    @pytest.mark.anyio
    async def test_sends_the_attachment_along(self, client, server):
        photo = Attachment.of('foto.png', 'image/png', b'png')

        await DiscordAnnouncements(client).to_group('12', Notice('Oi', '3EB0A', photo))

        file = server.system_channel.send.await_args.kwargs['file']
        assert (file.filename, file.fp.read()) == ('foto.png', b'png')

    @pytest.mark.anyio
    @pytest.mark.parametrize('chat', ['12', '20'])
    async def test_fails_without_a_channel_to_write_in(self, client, server, chat):
        for channel in server.text_channels:
            channel.permissions_for.return_value = discord.Permissions.none()

        announcements = DiscordAnnouncements(client)

        with pytest.raises(ExternalServiceError):
            await announcements.to_group(chat, OI)

    @pytest.mark.anyio
    async def test_a_broken_connection_may_have_delivered_it(self, client, server):
        server.system_channel.send.side_effect = aiohttp.ServerDisconnectedError
        announcements = DiscordAnnouncements(client)

        with pytest.raises(TimeoutError):
            await announcements.to_group('11', OI)


class TestAnnounceToPerson:
    @pytest.mark.anyio
    async def test_sends_in_private(self, client, person):
        assert await DiscordAnnouncements(client).to_person('123', OI) == '5/55'

        client.fetch_user.assert_awaited_once_with(123)
        assert person.send.await_args.kwargs['content'] == 'Oi'

    @pytest.mark.anyio
    @pytest.mark.parametrize('refusal', [discord.Forbidden, discord.NotFound])
    async def test_tells_who_takes_no_messages_from_a_failure(
        self, client, person, mocker, refusal
    ):
        person.send.side_effect = refusal(mocker.Mock(status=403), 'Cannot send messages')
        announcements = DiscordAnnouncements(client)

        with pytest.raises(PersonRefusedError):
            await announcements.to_person('123', OI)


class TestRetract:
    @pytest.mark.anyio
    async def test_deletes_the_message_where_it_was_posted(self, client, mocker):
        message = mocker.Mock(delete=mocker.AsyncMock())
        client.get_partial_messageable.return_value.get_partial_message.return_value = message

        await DiscordAnnouncements(client).retract('12', '11/911')

        client.get_partial_messageable.assert_called_once_with(11)
        client.get_partial_messageable().get_partial_message.assert_called_once_with(911)
        message.delete.assert_awaited_once_with()
