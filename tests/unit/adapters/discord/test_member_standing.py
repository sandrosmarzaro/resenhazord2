import discord
import pytest

from bot.adapters.discord.member_standing import standing
from bot.domain.models.member_session import MemberRole


@pytest.fixture
def member(mocker):
    return mocker.Mock(guild_permissions=discord.Permissions.none())


@pytest.fixture
def guild(mocker, member):
    return mocker.Mock(fetch_member=mocker.AsyncMock(return_value=member))


@pytest.fixture
def channel(mocker):
    channel = mocker.Mock()
    channel.guild.id = 7
    channel.permissions_for.return_value = discord.Permissions(view_channel=True)
    return channel


@pytest.fixture
def client(mocker, channel, guild):
    return mocker.Mock(
        fetch_channel=mocker.AsyncMock(return_value=channel),
        fetch_guild=mocker.AsyncMock(return_value=guild),
    )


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
        guild.fetch_member.assert_awaited_once_with(42)

    @pytest.mark.anyio
    async def test_someone_who_left_the_server_has_none(self, client, guild, mocker):
        gone = discord.NotFound(mocker.Mock(status=404, reason='Not Found'), 'Unknown Member')
        guild.fetch_member.side_effect = gone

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
