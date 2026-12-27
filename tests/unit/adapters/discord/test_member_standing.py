import discord
import pytest

from bot.adapters.discord.member_standing import group_name, standing
from bot.domain.models.people.member_session import MemberRole


@pytest.fixture
def member(mocker):
    return mocker.Mock(id=42, guild_permissions=discord.Permissions.none())


@pytest.fixture
def channel(mocker):
    channel = mocker.Mock()
    channel.permissions_for.return_value = discord.Permissions(view_channel=True)
    return channel


@pytest.fixture
def guild(mocker, member, channel):
    return mocker.Mock(
        fetch_member=mocker.AsyncMock(return_value=member),
        fetch_channel=mocker.AsyncMock(return_value=channel),
    )


@pytest.fixture
def client(mocker, guild):
    # What the client finds carries the guild of the cache, whose roles may be old.
    cached = mocker.Mock(id=10)
    cached.guild.id = 7
    cached.permissions_for.return_value = discord.Permissions.all()
    return mocker.Mock(
        fetch_channel=mocker.AsyncMock(return_value=cached),
        fetch_guild=mocker.AsyncMock(return_value=guild),
        http=mocker.Mock(get_thread_member=mocker.AsyncMock()),
    )


@pytest.fixture
def thread(mocker, client):
    thread = mocker.Mock(spec=discord.Thread, id=11, parent_id=10)
    thread.guild = mocker.Mock(id=7)
    thread.is_private.return_value = True
    client.fetch_channel.return_value = thread
    return thread


@pytest.fixture
def not_found(mocker):
    return discord.NotFound(mocker.Mock(status=404, reason='Not Found'), 'Unknown Member')


class TestStanding:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('permissions', 'expected'),
        [
            (discord.Permissions(administrator=True), MemberRole.ADMIN),
            (discord.Permissions(manage_guild=True), MemberRole.ADMIN),
            (discord.Permissions(send_messages=True), MemberRole.MEMBER),
        ],
        ids=['administrator', 'manages the server', 'member'],
    )
    async def test_reads_the_permissions_of_now(self, client, guild, member, permissions, expected):
        member.guild_permissions = permissions

        assert await standing(client, '10', '42') is expected
        client.fetch_channel.assert_awaited_once_with(10)
        client.fetch_guild.assert_awaited_once_with(7)
        guild.fetch_channel.assert_awaited_once_with(10)
        guild.fetch_member.assert_awaited_once_with(42)

    @pytest.mark.anyio
    async def test_someone_who_left_the_server_has_none(self, client, guild, not_found):
        guild.fetch_member.side_effect = not_found

        assert await standing(client, '10', '42') is None

    @pytest.mark.anyio
    async def test_someone_who_lost_the_channel_has_none(self, client, channel, member):
        channel.permissions_for.return_value = discord.Permissions.none()

        assert await standing(client, '10', '42') is None
        channel.permissions_for.assert_called_once_with(member)

    @pytest.mark.anyio
    async def test_a_private_channel_has_no_group(self, client, mocker):
        client.fetch_channel.return_value = mocker.Mock(spec=discord.DMChannel)

        assert await standing(client, '10', '42') is None


class TestGroupName:
    @pytest.mark.anyio
    async def test_is_the_server_and_the_channel(self, client, mocker):
        found = mocker.Mock(spec=discord.TextChannel)
        found.name, found.guild.name = 'geral', 'Resenha'
        client.fetch_channel.return_value = found

        assert await group_name(client, '10') == 'Resenha #geral'
        client.fetch_channel.assert_awaited_once_with(10)

    @pytest.mark.anyio
    async def test_a_private_channel_has_none(self, client, mocker):
        client.fetch_channel.return_value = mocker.Mock(spec=discord.DMChannel)

        assert await group_name(client, '10') is None


class TestThread:
    @pytest.mark.anyio
    async def test_a_public_thread_follows_its_channel(self, client, guild, thread):
        thread.is_private.return_value = False

        assert await standing(client, '11', '42') is MemberRole.MEMBER
        guild.fetch_channel.assert_awaited_once_with(10)
        client.http.get_thread_member.assert_not_awaited()

    @pytest.mark.anyio
    async def test_someone_in_a_private_thread_keeps_the_role(self, client, thread):
        assert await standing(client, '11', '42') is MemberRole.MEMBER
        client.http.get_thread_member.assert_awaited_once_with(11, 42)

    @pytest.mark.anyio
    async def test_someone_removed_from_a_private_thread_has_none(self, client, thread, not_found):
        client.http.get_thread_member.side_effect = not_found

        assert await standing(client, '11', '42') is None

    @pytest.mark.anyio
    async def test_who_manages_threads_sees_every_private_one(
        self, client, channel, thread, not_found
    ):
        channel.permissions_for.return_value = discord.Permissions(
            view_channel=True, manage_threads=True
        )
        client.http.get_thread_member.side_effect = not_found

        assert await standing(client, '11', '42') is MemberRole.MEMBER
