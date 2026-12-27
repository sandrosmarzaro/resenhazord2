import discord
import pytest

from bot.adapters.discord.agent_router import DiscordAgentRouter
from bot.adapters.discord.renderer import DiscordReply
from bot.application.commands.bot_switches import BotSwitches
from bot.domain.models.chats.switches import Flag, Switches
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import CommandScope
from bot.domain.models.contents.message import BotMessage
from bot.domain.models.contents.text_content import TextContent
from bot.infrastructure.database.switch_store import SqlSwitchStore


@pytest.fixture
def message(mocker):
    def _build(content: str, *, guild_id: int | None = None):
        msg = mocker.MagicMock(spec=discord.Message)
        msg.author = mocker.MagicMock()
        msg.author.id = 111
        msg.author.__eq__ = mocker.MagicMock(return_value=False)
        msg.content = content
        msg.channel = mocker.MagicMock()
        msg.channel.id = 222
        if guild_id is not None:
            msg.guild = mocker.MagicMock()
            msg.guild.id = guild_id
        else:
            msg.guild = None
        msg.reply = mocker.AsyncMock()
        return msg

    return _build


def _stub_agent(mocker, *, text: str):
    agent = mocker.MagicMock()
    agent.run = mocker.AsyncMock(return_value=mocker.MagicMock(text=text))
    return agent


@pytest.fixture
def registry(mocker):
    registry = mocker.MagicMock()
    registry.get_strategy.return_value = None
    return registry


def _core(mocker, agent, registry):
    config = mocker.AsyncMock()
    config.is_blocked.return_value = False
    config.switches = BotSwitches(SqlSwitchStore())
    return mocker.Mock(agent=agent, registry=registry, config=config)


def _stub_strategy(mocker, registry, *, run_returns):
    strategy_mock = mocker.MagicMock()
    strategy_mock.config.private = False
    strategy_mock.run = mocker.AsyncMock(return_value=run_returns)
    registry.get_strategy.return_value = strategy_mock
    return strategy_mock


class TestBuiltinPrefix:
    @pytest.mark.anyio
    async def test_clarify_prefix_replies_message(self, mocker, message, registry):
        agent = _stub_agent(mocker, text=',clarify:IA indisponível. Use o menu')
        msg = message('oi')

        router = DiscordAgentRouter(_core(mocker, agent, registry))
        await router.handle_dm(msg)

        msg.reply.assert_called()
        assert 'IA indisponível' in msg.reply.call_args[0][0]

    @pytest.mark.anyio
    async def test_suggest_prefix_replies_suggestion(self, mocker, message, registry):
        agent = _stub_agent(mocker, text=',suggest:Tente usar ,time')
        msg = message('oi')

        router = DiscordAgentRouter(_core(mocker, agent, registry))
        await router.handle_dm(msg)

        msg.reply.assert_called()
        assert 'Tente' in msg.reply.call_args[0][0]

    @pytest.mark.anyio
    async def test_clarify_prefix_suppresses_mentions(self, mocker, message, registry):
        agent = _stub_agent(mocker, text=',clarify:check @everyone')
        msg = message('oi')

        router = DiscordAgentRouter(_core(mocker, agent, registry))
        await router.handle_dm(msg)

        allowed = msg.reply.call_args[1]['allowed_mentions']
        assert allowed.everyone is False
        assert allowed.users is False
        assert allowed.roles is False

    @pytest.mark.anyio
    async def test_suggest_prefix_suppresses_mentions(self, mocker, message, registry):
        agent = _stub_agent(mocker, text=',suggest:try @here')
        msg = message('oi')

        router = DiscordAgentRouter(_core(mocker, agent, registry))
        await router.handle_dm(msg)

        allowed = msg.reply.call_args[1]['allowed_mentions']
        assert allowed.everyone is False
        assert allowed.users is False
        assert allowed.roles is False


class TestHandleDm:
    @pytest.mark.anyio
    async def test_runs_agent_then_strategy(self, mocker, message, registry):
        agent = _stub_agent(mocker, text=',table br g4')
        strategy_mock = _stub_strategy(mocker, registry, run_returns=[])
        msg = message('me mande o g4 do Brasileirão')

        router = DiscordAgentRouter(_core(mocker, agent, registry))
        await router.handle_dm(msg)

        agent.run.assert_called_once()
        call_data = agent.run.call_args.args[0]
        assert call_data.is_group is False
        assert call_data.platform == 'discord'
        strategy_mock.run.assert_called_once()
        msg.reply.assert_called()
        assert 'resposta' in msg.reply.call_args[0][0]

    @pytest.mark.anyio
    async def test_unknown_command_replies_not_recognized(self, mocker, message, registry):
        agent = _stub_agent(mocker, text=',foo')
        msg = message('foo bar baz')

        router = DiscordAgentRouter(_core(mocker, agent, registry))
        await router.handle_dm(msg)

        msg.reply.assert_called()
        assert 'reconhecido' in msg.reply.call_args[0][0]


class TestGate:
    @pytest.fixture
    def run(self, mocker, message, registry, mock_dev_list):
        async def _run(scope, *, enabled=True, blocked=False, channel_nsfw=True):
            strategy = _stub_strategy(mocker, registry, run_returns=[])
            strategy.config.scope = scope
            core = _core(mocker, _stub_agent(mocker, text=',cmd'), registry)
            core.config.is_enabled.return_value = enabled
            core.config.is_blocked.return_value = blocked
            msg = message('<@bot> manda', guild_id=456)
            msg.channel.is_nsfw.return_value = channel_nsfw
            await DiscordAgentRouter(core, dev_list=mock_dev_list).handle_mention(msg)
            return strategy, msg

        return _run

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('scope', 'state', 'reply'),
        [
            (CommandScope.NSFW, {'enabled': False}, 'neste chat'),
            (CommandScope.NSFW, {'channel_nsfw': False}, 'canais NSFW'),
            (CommandScope.DEV, {}, 'desenvolvedores'),
        ],
    )
    async def test_a_command_the_agent_picked_is_refused(self, run, scope, state, reply):
        strategy, msg = await run(scope, **state)

        strategy.run.assert_not_awaited()
        assert reply in msg.reply.call_args.args[0]

    @pytest.mark.anyio
    async def test_a_blocked_member_gets_no_reply(self, run):
        strategy, msg = await run(CommandScope.PUBLIC, blocked=True)

        strategy.run.assert_not_awaited()
        msg.reply.assert_not_awaited()

    @pytest.mark.anyio
    async def test_an_enabled_nsfw_command_runs(self, run):
        strategy, _ = await run(CommandScope.NSFW)

        strategy.run.assert_awaited_once()


class TestAgentOff:
    @pytest.mark.anyio
    async def test_answers_the_reason_without_the_agent(self, mocker, message, registry):
        agent = _stub_agent(mocker, text=',d20')
        core = _core(mocker, agent, registry)
        core.config.switches.current = Switches((Flag('agent', enabled=False, reason='Sem IA.'),))
        msg = message('oi')

        await DiscordAgentRouter(core).handle_dm(msg)

        msg.reply.assert_awaited_once_with('Sem IA.')
        agent.run.assert_not_called()


class TestPrivateCommand:
    @pytest.mark.anyio
    async def test_is_never_run_from_a_public_mention(self, mocker, message, registry):
        strategy = _stub_strategy(mocker, registry, run_returns=[])
        strategy.config.private = True
        msg = message('<@bot> login', guild_id=456)

        router = DiscordAgentRouter(_core(mocker, _stub_agent(mocker, text=',login'), registry))
        await router.handle_mention(msg)

        strategy.run.assert_not_awaited()
        assert '/' in msg.reply.call_args.args[0]


class TestHandleMention:
    @pytest.mark.anyio
    async def test_mention_dispatches_with_group_flag(self, mocker, message, registry):
        agent = _stub_agent(mocker, text=',d20')
        _stub_strategy(mocker, registry, run_returns=[])
        msg = message('<@bot> roll', guild_id=456)

        router = DiscordAgentRouter(_core(mocker, agent, registry))
        await router.handle_mention(msg)

        executor_call_data = agent.run.call_args.args[0]
        assert executor_call_data.is_group is True


class TestDispatchException:
    @pytest.mark.anyio
    async def test_generic_exception_replies_error(self, mocker, message, registry):
        agent = mocker.MagicMock()
        agent.run = mocker.AsyncMock(side_effect=RuntimeError('boom'))
        msg = message('test')

        router = DiscordAgentRouter(_core(mocker, agent, registry))
        await router._dispatch(msg, mocker.MagicMock())

        msg.reply.assert_called()
        assert 'Erro' in msg.reply.call_args[0][0]


class TestRunPipeline:
    @pytest.mark.anyio
    async def test_renders_and_sends_non_empty_messages(self, mocker, message, registry):
        agent = _stub_agent(mocker, text=',pub')
        bot_msg = BotMessage(jid='test', content=TextContent(text='hello'))
        _stub_strategy(mocker, registry, run_returns=[bot_msg])

        renderer_mock = mocker.MagicMock()
        renderer_mock.render_async = mocker.AsyncMock(
            return_value=DiscordReply(text='hello', embed=None, file=None)
        )
        msg = message('test')
        data = CommandData(text=',pub', jid='1', sender_jid='2', is_group=False, platform='discord')

        router = DiscordAgentRouter(_core(mocker, agent, registry), renderer=renderer_mock)
        await router._run_pipeline(msg, data)

        renderer_mock.render_async.assert_called_once_with(bot_msg)


class TestSendReply:
    @pytest.mark.anyio
    async def test_text_only_reply_suppresses_mentions(self, mocker, message):
        msg = message('test')
        router = DiscordAgentRouter(mocker.Mock())

        await router._send_reply(msg, DiscordReply(text='hello', embed=None, file=None))

        msg.reply.assert_called_once()
        assert msg.reply.call_args[0][0] == 'hello'
        allowed = msg.reply.call_args[1]['allowed_mentions']
        assert allowed.everyone is False
        assert allowed.users is False
        assert allowed.roles is False

    @pytest.mark.anyio
    async def test_empty_text_uses_placeholder(self, mocker, message):
        msg = message('test')
        router = DiscordAgentRouter(mocker.Mock())

        await router._send_reply(msg, DiscordReply(text=None, embed=mocker.MagicMock(), file=None))

        sent_text = msg.reply.call_args[0][0]
        assert sent_text == DiscordAgentRouter.EMPTY_TEXT_PLACEHOLDER

    @pytest.mark.anyio
    async def test_reply_with_file(self, mocker, message):
        msg = message('test')
        file_mock = mocker.MagicMock()
        router = DiscordAgentRouter(mocker.Mock())

        await router._send_reply(msg, DiscordReply(text='see attached', embed=None, file=file_mock))

        kwargs = msg.reply.call_args[1]
        assert kwargs['file'] is file_mock

    @pytest.mark.anyio
    async def test_reply_with_embed(self, mocker, message):
        msg = message('test')
        embed_mock = mocker.MagicMock()
        router = DiscordAgentRouter(mocker.Mock())

        await router._send_reply(msg, DiscordReply(text=None, embed=embed_mock, file=None))

        kwargs = msg.reply.call_args[1]
        assert kwargs['embed'] is embed_mock


class TestGroupData:
    def test_group_data_sets_is_group_true(self, message):
        msg = message('hello', guild_id=123)

        data = DiscordAgentRouter._group_data(msg)

        assert data.is_group is True
        assert data.platform == 'discord'
        assert str(msg.channel.id) == data.jid


class TestReplyMediaCap:
    @pytest.mark.anyio
    async def test_caps_a_guild_reply_at_the_guilds_upload_limit(self, mocker, message, registry):
        msg = message('<@bot> dl', guild_id=123)
        msg.guild.filesize_limit = 50 * 1024 * 1024
        agent = _stub_agent(mocker, text='')
        router = DiscordAgentRouter(_core(mocker, agent, registry))

        await router.handle_mention(msg)

        assert agent.run.await_args.args[0].reply_media_max_bytes == msg.guild.filesize_limit

    @pytest.mark.anyio
    async def test_caps_a_dm_reply_at_discords_default_upload_limit(
        self, mocker, message, registry
    ):
        agent = _stub_agent(mocker, text='')
        router = DiscordAgentRouter(_core(mocker, agent, registry))

        await router.handle_dm(message('dl'))

        sent = agent.run.await_args.args[0]
        assert sent.reply_media_max_bytes == discord.utils.DEFAULT_FILE_SIZE_LIMIT_BYTES
