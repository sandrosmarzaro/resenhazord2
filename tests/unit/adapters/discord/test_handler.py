from typing import TYPE_CHECKING

import discord
import httpx
import pytest
from fakeredis.aioredis import FakeRedis

from bot.adapters.discord.handler import DiscordInteractionHandler
from bot.application.bot_core import BotCore
from bot.application.message_preprocess import preprocess_messages
from bot.domain.commands.base import ArgType, Command, CommandConfig, CommandScope, OptionDef
from bot.domain.constants import COMMAND_OFF_IN_CHAT
from bot.domain.exceptions import BotError
from bot.domain.models.contents.audio_content import AudioBufferContent, AudioContent
from bot.domain.models.contents.image_content import ImageBufferContent, ImageContent
from bot.domain.models.contents.text_content import TextContent
from bot.domain.models.message import BotMessage
from bot.domain.services.dev_list import DevListService
from bot.infrastructure.execution_store import ExecutionStore

if TYPE_CHECKING:
    from bot.domain.models.command_data import CommandData


def make_interaction(
    mocker,
    command_name: str = 'd20',
    user_id: int = 999888777,
    guild_id: int | None = 1234567890,
    display_name: str = 'TestUser',
):
    interaction = mocker.MagicMock()
    interaction.command = mocker.MagicMock()
    interaction.command.name = command_name
    interaction.channel_id = 111222333
    interaction.user = mocker.MagicMock()
    interaction.user.id = user_id
    interaction.user.display_name = display_name
    interaction.id = 555666777
    interaction.guild_id = guild_id
    return interaction


def make_strategy(mocker, messages: list[BotMessage]):
    strategy = mocker.MagicMock()
    strategy.run = mocker.AsyncMock(return_value=messages)
    return strategy


@pytest.fixture
def handler(bot_core, mock_config_service):
    return DiscordInteractionHandler(bot_core, config_service=mock_config_service)


@pytest.fixture
def port(mocker):
    port = mocker.AsyncMock()
    port.send_message = mocker.AsyncMock()
    port.send_followup = mocker.AsyncMock(side_effect=['901', '902', '903'])
    port.defer = mocker.AsyncMock()
    port.is_deferred = False
    return port


class TestHandle:
    @pytest.mark.anyio
    async def test_defers_before_executing(self, handler, port, mocker):
        interaction = make_interaction(mocker)
        strategy = make_strategy(
            mocker, [BotMessage(jid='111', content=TextContent(text='roll: 7'))]
        )
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=mocker.MagicMock(get_strategy=mocker.MagicMock(return_value=strategy)),
        )

        await handler.handle(port, interaction)

        port.defer.assert_called_once()

    @pytest.mark.anyio
    async def test_text_command_sends_followup(self, handler, port, mocker):
        interaction = make_interaction(mocker)
        strategy = make_strategy(
            mocker, [BotMessage(jid='111', content=TextContent(text='Aqui esta sua rolada: 7 🎲'))]
        )
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=mocker.MagicMock(get_strategy=mocker.MagicMock(return_value=strategy)),
        )

        await handler.handle(port, interaction)

        port.send_followup.assert_called_once()
        call_args = port.send_followup.call_args
        assert call_args[1]['embed'] is not None
        assert 'Aqui esta sua rolada: 7 🎲' in call_args[1]['embed'].description

    @pytest.mark.anyio
    async def test_image_command_sends_embed(self, handler, port, mocker):
        interaction = make_interaction(mocker)
        strategy = make_strategy(
            mocker,
            [BotMessage(jid='111', content=ImageContent(url='https://example.com/img.jpg'))],
        )
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=mocker.MagicMock(get_strategy=mocker.MagicMock(return_value=strategy)),
        )
        mock_response = mocker.MagicMock()
        mock_response.content = b'image-bytes'
        mocker.patch(
            'bot.application.message_preprocess.HttpClient.get', return_value=mock_response
        )

        await handler.handle(port, interaction)

        call_kwargs = port.send_followup.call_args
        assert call_kwargs.kwargs['embed'] is not None
        assert call_kwargs.kwargs['file'] is not None
        assert call_kwargs.args[0] is None

    @pytest.mark.anyio
    async def test_no_command_name_returns_early(self, handler, port, mocker):
        interaction = make_interaction(mocker)
        interaction.command = None
        mocker.patch('bot.adapters.discord.handler.CommandRegistry.instance')

        await handler.handle(port, interaction)

        port.send_message.assert_not_called()
        port.defer.assert_not_called()

    @pytest.mark.anyio
    async def test_no_match_sends_error(self, handler, port, mocker):
        interaction = make_interaction(mocker, command_name='unknown')
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=mocker.MagicMock(get_strategy=mocker.MagicMock(return_value=None)),
        )

        await handler.handle(port, interaction)

        port.send_message.assert_called_once()
        assert 'reconhecido' in port.send_message.call_args[0][0]

    @pytest.mark.anyio
    async def test_bot_error_sends_user_message(self, handler, port, mocker):
        interaction = make_interaction(mocker)
        strategy = mocker.MagicMock()
        strategy.run = mocker.AsyncMock(side_effect=BotError('Erro amigavel'))
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=mocker.MagicMock(get_strategy=mocker.MagicMock(return_value=strategy)),
        )

        await handler.handle(port, interaction)

        port.send_followup.assert_called_once_with('Erro amigavel', embed=None, file=None)

    @pytest.mark.anyio
    async def test_generic_error_sends_fallback(self, handler, port, mocker):
        interaction = make_interaction(mocker)
        strategy = mocker.MagicMock()
        strategy.run = mocker.AsyncMock(side_effect=RuntimeError('boom'))
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=mocker.MagicMock(get_strategy=mocker.MagicMock(return_value=strategy)),
        )

        await handler.handle(port, interaction)

        port.send_followup.assert_called_once()
        assert 'erro' in port.send_followup.call_args[0][0]

    @pytest.mark.anyio
    async def test_empty_messages_sends_no_response(self, handler, port, mocker):
        interaction = make_interaction(mocker)
        strategy = make_strategy(mocker, [])
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=mocker.MagicMock(get_strategy=mocker.MagicMock(return_value=strategy)),
        )

        await handler.handle(port, interaction)

        port.send_followup.assert_called_once()
        assert 'resposta' in port.send_followup.call_args[0][0]

    @pytest.mark.anyio
    async def test_builds_command_data_correctly(self, handler, port, mocker):
        interaction = make_interaction(
            mocker,
            command_name='d20',
            user_id=999,
            guild_id=777,
            display_name='Alice',
        )
        interaction.channel_id = 111
        interaction.id = 555
        captured: list[CommandData] = []
        strategy = mocker.MagicMock()
        strategy.run = mocker.AsyncMock(
            side_effect=lambda data: (
                captured.append(data)  # type: ignore[arg-type]
                or [BotMessage(jid='111', content=TextContent(text='ok'))]
            ),
        )
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=mocker.MagicMock(get_strategy=mocker.MagicMock(return_value=strategy)),
        )

        await handler.handle(port, interaction)

        assert len(captured) == 1
        data = captured[0]
        assert data.text == ',d20'
        assert data.jid == '111'
        assert data.sender_jid == '999'
        assert data.message_id == '555'
        assert data.is_group is True
        assert data.push_name == 'Alice'

    @pytest.mark.anyio
    async def test_is_group_false_when_no_guild(self, handler, port, mocker):
        interaction = make_interaction(mocker, guild_id=None)
        captured: list[CommandData] = []
        strategy = mocker.MagicMock()
        strategy.config.group_only = False
        strategy.config.scope = 'public'
        strategy.run = mocker.AsyncMock(
            side_effect=lambda data: (
                captured.append(data)  # type: ignore[arg-type]
                or [BotMessage(jid='111', content=TextContent(text='ok'))]
            ),
        )
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=mocker.MagicMock(get_strategy=mocker.MagicMock(return_value=strategy)),
        )

        await handler.handle(port, interaction)

        assert captured[0].is_group is False


class TestBuildCommandText:
    def _make_strategy(self, mocker, config: CommandConfig):
        strategy = mocker.MagicMock(spec=Command)
        strategy.config = config
        return strategy

    def _make_handler(self, mocker, strategy) -> DiscordInteractionHandler:
        handler = DiscordInteractionHandler(mocker.Mock())
        registry = mocker.MagicMock()
        registry.get_by_name = mocker.MagicMock(return_value=strategy)
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=registry,
        )
        return handler

    def test_simple_command(self, mocker):
        config = CommandConfig(name='d20')
        strategy = self._make_strategy(mocker, config)
        handler = self._make_handler(mocker, strategy)

        result = handler._build_command_text('d20', {})

        assert result == ',d20'

    def test_command_with_args(self, mocker):
        config = CommandConfig(name='horoscopo', args=ArgType.OPTIONAL)
        strategy = self._make_strategy(mocker, config)
        handler = self._make_handler(mocker, strategy)

        result = handler._build_command_text('horoscopo', {'args': 'leao'})

        assert result == ',horoscopo leao'

    def test_command_with_option(self, mocker):
        config = CommandConfig(
            name='stic',
            options=[OptionDef(name='type', values=['crop', 'full', 'circle', 'rounded'])],
        )
        strategy = self._make_strategy(mocker, config)
        handler = self._make_handler(mocker, strategy)

        result = handler._build_command_text('stic', {'type': 'crop'})

        assert result == ',stic crop'

    def test_pattern_option_value_gets_name_prefix(self, mocker):
        config = CommandConfig(name='filme', options=[OptionDef(name='top', pattern=r'top\d+')])
        strategy = self._make_strategy(mocker, config)
        handler = self._make_handler(mocker, strategy)

        result = handler._build_command_text('filme', {'top': '1'})

        assert result == ',filme top1'

    def test_pattern_option_value_matching_pattern_kept_as_is(self, mocker):
        config = CommandConfig(
            name='áudio',
            options=[OptionDef(name='lang', pattern=r'[A-Za-z]{2}-[A-Za-z]{2}')],
            args=ArgType.REQUIRED,
        )
        strategy = self._make_strategy(mocker, config)
        handler = self._make_handler(mocker, strategy)

        result = handler._build_command_text('áudio', {'lang': 'en-us', 'args': 'test sound'})

        assert result == ',áudio en-us test sound'

    def test_command_with_flag_true(self, mocker):
        config = CommandConfig(name='bandeira', flags=['detail'])
        strategy = self._make_strategy(mocker, config)
        handler = self._make_handler(mocker, strategy)

        result = handler._build_command_text('bandeira', {'detail': True})

        assert result == ',bandeira detail'

    def test_command_with_flag_none_skipped(self, mocker):
        config = CommandConfig(name='bandeira', flags=['detail'])
        strategy = self._make_strategy(mocker, config)
        handler = self._make_handler(mocker, strategy)

        result = handler._build_command_text('bandeira', {'detail': None})

        assert result == ',bandeira'

    def test_command_with_required_args(self, mocker):
        config = CommandConfig(
            name='dl',
            args=ArgType.REQUIRED,
            args_pattern=r'https?://\S+[\s\S]*',
            args_label='url',
        )
        strategy = self._make_strategy(mocker, config)
        handler = self._make_handler(mocker, strategy)

        result = handler._build_command_text('dl', {'args': 'https://x.com/video/123'})

        assert result == ',dl https://x.com/video/123'

    def test_command_with_all(self, mocker):
        config = CommandConfig(
            name='filme',
            options=[OptionDef(name='mode', values=['top', 'popular'])],
            flags=['detail'],
            args=ArgType.OPTIONAL,
        )
        strategy = self._make_strategy(mocker, config)
        handler = self._make_handler(mocker, strategy)

        result = handler._build_command_text(
            'filme', {'mode': 'top', 'detail': True, 'args': 'Batman'}
        )

        assert result == ',filme top detail Batman'


class TestNsfwAndGroupOnly:
    def _make_nsfw_strategy(self, mocker):
        strategy = make_strategy(mocker, [BotMessage(jid='111', content=TextContent(text='ok'))])
        strategy.config = mocker.MagicMock()
        strategy.config.scope = CommandScope.NSFW
        strategy.config.group_only = False
        return strategy

    def _make_group_only_strategy(self, mocker):
        strategy = make_strategy(mocker, [BotMessage(jid='111', content=TextContent(text='ok'))])
        strategy.config = mocker.MagicMock()
        strategy.config.scope = CommandScope.PUBLIC
        strategy.config.group_only = True
        return strategy

    @pytest.mark.anyio
    async def test_nsfw_in_sfw_channel_blocked(self, handler, port, mocker):
        interaction = make_interaction(mocker)
        interaction.channel = mocker.MagicMock()
        interaction.channel.nsfw = False
        strategy = self._make_nsfw_strategy(mocker)
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=mocker.MagicMock(get_strategy=mocker.MagicMock(return_value=strategy)),
        )

        await handler.handle(port, interaction)

        port.send_followup.assert_called_once()
        assert 'NSFW' in port.send_followup.call_args[0][0]

    @pytest.mark.anyio
    async def test_nsfw_in_sfw_channel_counts_a_rejection(self, handler, port, mocker):
        rejections = mocker.patch('bot.infrastructure.metrics._rejections')
        interaction = make_interaction(mocker)
        interaction.channel = mocker.MagicMock()
        interaction.channel.nsfw = False
        strategy = self._make_nsfw_strategy(mocker)
        strategy.config.name = 'porno'
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=mocker.MagicMock(get_strategy=mocker.MagicMock(return_value=strategy)),
        )

        await handler.handle(port, interaction)

        rejections.add.assert_called_once_with(
            1,
            {'reason': 'nsfw_channel', 'command.name': 'porno', 'command.scope': CommandScope.NSFW},
        )

    @pytest.mark.anyio
    async def test_nsfw_in_nsfw_channel_allowed(self, handler, port, mocker):
        interaction = make_interaction(mocker)
        interaction.channel = mocker.MagicMock()
        interaction.channel.nsfw = True
        strategy = self._make_nsfw_strategy(mocker)
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=mocker.MagicMock(get_strategy=mocker.MagicMock(return_value=strategy)),
        )

        await handler.handle(port, interaction)

        strategy.run.assert_called_once()

    @pytest.mark.anyio
    async def test_group_only_in_dm_blocked(self, handler, port, mocker):
        interaction = make_interaction(mocker, guild_id=None)
        strategy = self._make_group_only_strategy(mocker)
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=mocker.MagicMock(get_strategy=mocker.MagicMock(return_value=strategy)),
        )

        await handler.handle(port, interaction)

        port.send_message.assert_called_once()
        assert 'servidores' in port.send_message.call_args[0][0]
        strategy.run.assert_not_called()


class TestRegisterName:
    def test_register_name_maps_discord_to_registry(self, bot_core):
        handler = DiscordInteractionHandler(bot_core)
        handler.register_name('rule-34', ',rule 34')
        assert handler._name_map['rule-34'] == ',rule 34'

    def test_build_command_text_uses_name_map(self, bot_core, mocker):
        handler = DiscordInteractionHandler(bot_core)
        handler.register_name('rule-34', ',rule 34')
        config = CommandConfig(name='rule 34')
        strategy = mocker.MagicMock(spec=Command)
        strategy.config = config
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=mocker.MagicMock(get_by_name=mocker.MagicMock(return_value=strategy)),
        )

        result = handler._build_command_text('rule-34', {})

        assert result == ',rule 34'

    def test_build_command_text_falls_back_to_prefix_when_not_in_map(self, bot_core, mocker):
        handler = DiscordInteractionHandler(bot_core)
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=mocker.MagicMock(get_by_name=mocker.MagicMock(return_value=None)),
        )

        result = handler._build_command_text('d20', {})

        assert result == ',d20'


class TestPreprocessMessages:
    JID = 'test-jid'

    @pytest.mark.anyio
    async def test_audio_content_downloads_and_converts(self, mocker):
        mock_response = mocker.MagicMock()
        mock_response.content = b'audio-bytes'
        mocker.patch(
            'bot.application.message_preprocess.HttpClient.get',
            return_value=mock_response,
        )
        messages = [
            BotMessage(jid=self.JID, content=AudioContent(url='https://tts.example.com/audio'))
        ]

        result = await preprocess_messages(messages)

        assert len(result) == 1
        assert isinstance(result[0].content, AudioBufferContent)
        assert result[0].content.data == b'audio-bytes'
        assert result[0].content.type == 'audio_mp3'

    @pytest.mark.anyio
    async def test_http_image_downloads_and_converts(self, mocker):
        mock_response = mocker.MagicMock()
        mock_response.content = b'image-bytes'
        mocker.patch(
            'bot.application.message_preprocess.HttpClient.get',
            return_value=mock_response,
        )
        messages = [
            BotMessage(
                jid=self.JID,
                content=ImageContent(url='http://gatherer.wizards.com/img.jpg', caption='cap'),
            )
        ]

        result = await preprocess_messages(messages)

        assert len(result) == 1
        assert isinstance(result[0].content, ImageBufferContent)
        assert result[0].content.data == b'image-bytes'
        assert result[0].content.caption == 'cap'

    @pytest.mark.anyio
    async def test_https_image_downloads_and_converts(self, mocker):
        mock_response = mocker.MagicMock()
        mock_response.content = b'image-bytes'
        mocker.patch(
            'bot.application.message_preprocess.HttpClient.get',
            return_value=mock_response,
        )
        messages = [
            BotMessage(jid=self.JID, content=ImageContent(url='https://example.com/img.jpg'))
        ]

        result = await preprocess_messages(messages)

        assert len(result) == 1
        assert isinstance(result[0].content, ImageBufferContent)
        assert result[0].content.data == b'image-bytes'

    @pytest.mark.anyio
    async def test_text_content_passes_through(self, mocker):
        mocker.patch('bot.application.message_preprocess.HttpClient.get')
        messages = [BotMessage(jid=self.JID, content=TextContent(text='hello'))]

        result = await preprocess_messages(messages)

        assert result == messages

    @pytest.mark.anyio
    async def test_audio_download_failure_falls_back_to_original(self, mocker):
        mocker.patch(
            'bot.application.message_preprocess.HttpClient.get',
            side_effect=httpx.ConnectError('network error'),
        )
        original = BotMessage(jid=self.JID, content=AudioContent(url='https://broken.com/audio'))
        result = await preprocess_messages([original])

        assert result[0] is original


class TestPerGroupConfig:
    @pytest.mark.anyio
    async def test_disabled_in_chat_blocks_and_notifies(
        self, handler, port, mocker, mock_config_service
    ):
        mock_config_service.is_enabled.return_value = False
        interaction = make_interaction(mocker)
        strategy = make_strategy(
            mocker, [BotMessage(jid='111', content=TextContent(text='roll: 7'))]
        )
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=mocker.MagicMock(get_strategy=mocker.MagicMock(return_value=strategy)),
        )

        await handler.handle(port, interaction)

        port.send_followup.assert_awaited_once_with(COMMAND_OFF_IN_CHAT)
        strategy.run.assert_not_called()

    @pytest.mark.anyio
    async def test_a_blocked_member_gets_no_reply(
        self, bot_core, port, mocker, mock_config_service, mock_dev_list
    ):
        mock_config_service.is_blocked.return_value = True
        handler = DiscordInteractionHandler(
            bot_core, config_service=mock_config_service, dev_list=mock_dev_list
        )
        strategy = make_strategy(
            mocker, [BotMessage(jid='111', content=TextContent(text='roll: 7'))]
        )
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=mocker.MagicMock(get_strategy=mocker.MagicMock(return_value=strategy)),
        )

        await handler.handle(port, make_interaction(mocker))

        port.send_followup.assert_not_called()
        strategy.run.assert_not_called()


class TestAdminStamping:
    def _member(self, mocker, *, administrator: bool, manage_guild: bool):
        member = mocker.MagicMock(spec=discord.Member)
        member.id = 42
        member.display_name = 'Admin'
        member.guild_permissions.administrator = administrator
        member.guild_permissions.manage_guild = manage_guild
        return member

    def test_guild_admin_is_stamped_true(self, mocker):
        interaction = make_interaction(mocker)
        interaction.user = self._member(mocker, administrator=True, manage_guild=False)

        data = DiscordInteractionHandler._build_command_data(interaction, ',config')

        assert data.is_admin is True

    def test_guild_non_admin_is_stamped_false(self, mocker):
        interaction = make_interaction(mocker)
        interaction.user = self._member(mocker, administrator=False, manage_guild=False)

        data = DiscordInteractionHandler._build_command_data(interaction, ',config')

        assert data.is_admin is False

    def test_dm_has_no_admin(self, mocker):
        interaction = make_interaction(mocker, guild_id=None)

        data = DiscordInteractionHandler._build_command_data(interaction, ',config')

        assert data.is_admin is None


class TestReplyMediaCap:
    @pytest.mark.anyio
    async def test_caps_reply_media_at_the_limit_discord_reports_for_the_interaction(
        self, handler, port, mocker
    ):
        interaction = make_interaction(mocker, command_name='dl')
        interaction.filesize_limit = 25 * 1024 * 1024
        strategy = make_strategy(mocker, [BotMessage(jid='111', content=TextContent(text='ok'))])
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=mocker.MagicMock(get_strategy=mocker.MagicMock(return_value=strategy)),
        )

        await handler.handle(port, interaction)

        assert strategy.run.await_args.args[0].reply_media_max_bytes == interaction.filesize_limit


class TestScopeGating:
    DEV_ONLY = 'Esse comando é apenas para desenvolvedores. 🛠️'
    DISABLED = 'Esse comando está desativado. 🚫'

    @pytest.mark.anyio
    async def test_refuses_a_dev_command_to_a_non_dev(self, handler, port, mocker):
        mocker.patch.object(DevListService, 'is_dev', mocker.AsyncMock(return_value=False))
        strategy = make_strategy(mocker, [])
        strategy.config.scope = CommandScope.DEV
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=mocker.MagicMock(get_strategy=mocker.MagicMock(return_value=strategy)),
        )

        await handler.handle(port, make_interaction(mocker, command_name='dev'))

        port.send_followup.assert_awaited_once_with(self.DEV_ONLY)
        strategy.run.assert_not_called()

    @pytest.mark.anyio
    async def test_refuses_a_disabled_command(self, handler, port, mocker):
        strategy = make_strategy(mocker, [])
        strategy.config.scope = CommandScope.DISABLED
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=mocker.MagicMock(get_strategy=mocker.MagicMock(return_value=strategy)),
        )

        await handler.handle(port, make_interaction(mocker))

        port.send_followup.assert_awaited_once_with(self.DISABLED)
        strategy.run.assert_not_called()

    @pytest.mark.anyio
    async def test_admits_a_dev_registered_from_discord(self, handler, port, mocker):
        registered = 'discord:999888777'
        collection = mocker.MagicMock()
        collection.find_one = mocker.AsyncMock(
            side_effect=lambda query: (
                {'_id': registered} if registered in query['_id']['$in'] else None
            )
        )
        mocker.patch(
            'bot.infrastructure.mongodb.MongoDBConnection.collection', return_value=collection
        )
        strategy = make_strategy(mocker, [BotMessage(jid='111', content=TextContent(text='devs'))])
        strategy.config.scope = CommandScope.DEV
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=mocker.MagicMock(get_strategy=mocker.MagicMock(return_value=strategy)),
        )

        await handler.handle(port, make_interaction(mocker, command_name='dev'))

        strategy.run.assert_awaited_once()


class TestExecutionRecord:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.fixture
    def store(self):
        return ExecutionStore(FakeRedis())

    @pytest.fixture
    def handler(self, store, mocker, mock_config_service):
        core = BotCore(mocker.AsyncMock(), store)
        return DiscordInteractionHandler(core, config_service=mock_config_service)

    @staticmethod
    def _route(mocker, strategy):
        mocker.patch(
            'bot.adapters.discord.handler.CommandRegistry.instance',
            return_value=mocker.MagicMock(get_strategy=mocker.MagicMock(return_value=strategy)),
        )

    @pytest.mark.anyio
    async def test_a_reply_is_recorded_under_its_message_id(self, handler, port, mocker, store):
        message = BotMessage(jid='111', content=TextContent(text='roll: 7'))
        self._route(mocker, make_strategy(mocker, [message]))

        await handler.handle(port, make_interaction(mocker))

        record = await store.find('discord', '111222333', '901')
        assert (record['platform'], record['replies']) == ('discord', {'901': 'roll: 7'})

    @pytest.mark.anyio
    async def test_an_error_reply_is_recorded_too(self, handler, port, mocker, store):
        strategy = mocker.MagicMock()
        strategy.run = mocker.AsyncMock(side_effect=BotError('Moeda inválida'))
        self._route(mocker, strategy)

        await handler.handle(port, make_interaction(mocker))

        record = await store.find('discord', '111222333', '901')
        assert record['replies'] == {'901': 'Moeda inválida'}

    @pytest.mark.anyio
    async def test_a_file_reply_is_remembered_by_its_kind(self, handler, port, mocker, store):
        message = BotMessage(jid='111', content=AudioBufferContent(data=b'\x01'))
        self._route(mocker, make_strategy(mocker, [message]))

        await handler.handle(port, make_interaction(mocker))

        record = await store.find('discord', '111222333', '901')
        assert record['replies'] == {'901': 'file'}
