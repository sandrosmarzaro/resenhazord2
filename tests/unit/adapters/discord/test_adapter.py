import discord
import pytest

from bot.adapters.discord.adapter import DiscordInteractionAdapter


@pytest.fixture
def interaction(mocker):
    interaction = mocker.MagicMock()
    interaction.response = mocker.MagicMock()
    interaction.response.send_message = mocker.AsyncMock()
    interaction.response.defer = mocker.AsyncMock()
    interaction.delete_original_response = mocker.AsyncMock()
    interaction.followup = mocker.MagicMock()
    interaction.followup.send = mocker.AsyncMock(return_value=mocker.MagicMock(id=1234567890))
    return interaction


@pytest.fixture
def adapter(interaction):
    return DiscordInteractionAdapter(interaction)


class TestSend:
    @pytest.mark.anyio
    async def test_returns_the_id_of_the_first_answer(self, adapter, interaction):
        interaction.response.send_message.return_value.message_id = 77

        assert await adapter.send('hello') == '77'

    @pytest.mark.anyio
    async def test_text_only(self, adapter, interaction):
        await adapter.send('hello')

        interaction.response.send_message.assert_called_once_with(content='hello')

    @pytest.mark.anyio
    async def test_embed_only(self, adapter, interaction):
        embed = discord.Embed(description='test')

        await adapter.send(embed=embed)

        interaction.response.send_message.assert_called_once_with(embed=embed)

    @pytest.mark.anyio
    async def test_file_only(self, adapter, interaction, mocker):
        file = mocker.MagicMock(spec=discord.File)

        await adapter.send(file=file)

        interaction.response.send_message.assert_called_once_with(file=file)

    @pytest.mark.anyio
    async def test_all_three(self, adapter, interaction, mocker):
        embed = discord.Embed()
        file = mocker.MagicMock(spec=discord.File)

        await adapter.send('text', embed=embed, file=file)

        interaction.response.send_message.assert_called_once_with(
            content='text', embed=embed, file=file
        )

    @pytest.mark.anyio
    async def test_deferred_routes_to_followup(self, adapter, interaction):
        await adapter.defer()

        await adapter.send('follow up')

        interaction.response.send_message.assert_not_called()
        interaction.followup.send.assert_called_once_with(content='follow up', wait=True)


class TestDefer:
    @pytest.mark.anyio
    async def test_delegates_to_interaction_response(self, adapter, interaction):
        await adapter.defer()

        interaction.response.defer.assert_called_once()


class TestDismiss:
    @pytest.mark.anyio
    async def test_deletes_the_deferred_answer(self, adapter, interaction):
        await adapter.defer()

        await adapter.dismiss()

        interaction.delete_original_response.assert_awaited_once_with()


class TestSendAfterDefer:
    @pytest.mark.anyio
    async def test_returns_the_id_of_the_message_it_sent(self, adapter):
        await adapter.defer()

        assert await adapter.send('follow up text') == '1234567890'

    @pytest.mark.anyio
    async def test_text_only(self, adapter, interaction):
        await adapter.defer()

        await adapter.send('follow up text')

        interaction.followup.send.assert_called_once_with(content='follow up text', wait=True)

    @pytest.mark.anyio
    async def test_embed_only(self, adapter, interaction):
        embed = discord.Embed(description='test')
        await adapter.defer()

        await adapter.send(embed=embed)

        interaction.followup.send.assert_called_once_with(embed=embed, wait=True)

    @pytest.mark.anyio
    async def test_file_only(self, adapter, interaction, mocker):
        file = mocker.MagicMock(spec=discord.File)
        await adapter.defer()

        await adapter.send(file=file)

        interaction.followup.send.assert_called_once_with(file=file, wait=True)

    @pytest.mark.anyio
    async def test_all_three(self, adapter, interaction, mocker):
        embed = discord.Embed()
        file = mocker.MagicMock(spec=discord.File)
        await adapter.defer()

        await adapter.send('text', embed=embed, file=file)

        interaction.followup.send.assert_called_once_with(
            content='text', embed=embed, file=file, wait=True
        )


class TestEphemeral:
    @pytest.mark.anyio
    async def test_only_the_person_sees_the_replies(self, adapter, interaction):
        await adapter.defer(ephemeral=True)

        await adapter.send('segredo')

        interaction.response.defer.assert_awaited_once_with(ephemeral=True)
        interaction.followup.send.assert_awaited_once_with(
            content='segredo', ephemeral=True, wait=True
        )
