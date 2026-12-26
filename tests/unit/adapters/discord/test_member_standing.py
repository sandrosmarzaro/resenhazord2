import discord
import pytest

from bot.adapters.discord.member_standing import standing
from bot.domain.models.member_session import MemberRole


@pytest.fixture
def channel(mocker):
    member = mocker.Mock(guild_permissions=discord.Permissions.none())
    return mocker.Mock(guild=mocker.Mock(fetch_member=mocker.AsyncMock(return_value=member)))


@pytest.fixture
def client(mocker, channel):
    return mocker.Mock(
        get_channel=mocker.Mock(return_value=channel),
        fetch_channel=mocker.AsyncMock(return_value=channel),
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
    async def test_reads_the_permissions_of_now(self, client, channel, permissions, expected):
        channel.guild.fetch_member.return_value.guild_permissions = permissions

        assert await standing(client, '10', '42') is expected
        channel.guild.fetch_member.assert_awaited_once_with(42)

    @pytest.mark.anyio
    async def test_someone_who_left_the_server_has_none(self, client, channel, mocker):
        gone = discord.NotFound(mocker.Mock(status=404, reason='Not Found'), 'Unknown Member')
        channel.guild.fetch_member.side_effect = gone

        assert await standing(client, '10', '42') is None

    @pytest.mark.anyio
    async def test_fetches_a_channel_out_of_the_cache(self, client):
        client.get_channel.return_value = None

        assert await standing(client, '10', '42') is MemberRole.MEMBER
        client.fetch_channel.assert_awaited_once_with(10)

    @pytest.mark.anyio
    async def test_a_private_channel_has_no_group(self, client, mocker):
        client.get_channel.return_value = mocker.Mock(spec=discord.DMChannel)

        assert await standing(client, '10', '42') is None
