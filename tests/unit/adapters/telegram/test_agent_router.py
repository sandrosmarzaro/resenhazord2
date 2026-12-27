from dataclasses import replace

import pytest
from fakeredis.aioredis import FakeRedis
from telegram.constants import ChatType
from telegram.error import Forbidden

from bot.adapters.telegram.agent_router import TelegramAgentRouter
from bot.adapters.telegram.renderer import TelegramResponseRenderer
from bot.domain.exceptions import BotError
from bot.domain.models.command.config import CommandScope, Platform
from bot.domain.models.contents.image_content import ImageContent
from bot.domain.models.contents.message import BotMessage, MediaUrl
from bot.domain.models.contents.text_content import TextContent
from bot.infrastructure.bug_report.execution_store import ExecutionStore
from tests.factories.command_data import PrivateCommandDataFactory
from tests.unit.adapters.telegram.conftest import (
    DEFAULT_CHAT_ID,
    DEFAULT_USER_ID,
    make_mention_update,
    make_strategy,
    make_update,
    stub_agent,
    stub_registry,
)


def _data():
    return PrivateCommandDataFactory(text=',d20', jid='123', platform=Platform.TELEGRAM)


def _ok_message() -> BotMessage:
    return BotMessage(jid='1', content=TextContent(text='pong'))


class TestBuiltinPrefix:
    @pytest.mark.anyio
    async def test_clarify_prefix_replies_message(self, agent, handler, port, mocker, registry):
        stub_agent(mocker, agent, returns_text=',clarify:IA indisponível. Use ,menu')
        stub_registry(registry, strategy=None)

        await handler.handle(port, make_update('oi'))

        sent = port.send.call_args.args[0]
        assert 'IA indisponível' in sent.text
        assert ',menu' in sent.text

    @pytest.mark.anyio
    async def test_suggest_prefix_replies_suggestion(self, agent, handler, port, mocker, registry):
        stub_agent(mocker, agent, returns_text=',suggest:Tente usar ,time')
        stub_registry(registry, strategy=None)

        await handler.handle(port, make_update('oi'))

        sent = port.send.call_args.args[0]
        assert 'Tente' in sent.text

    @pytest.mark.anyio
    async def test_clarify_text_is_escaped_for_html(self, agent, handler, port, mocker, registry):
        stub_agent(mocker, agent, returns_text=',clarify:Use ,drive <categoria> & cia')
        stub_registry(registry, strategy=None)

        await handler.handle(port, make_update('oi'))

        sent = port.send.call_args.args[0]
        assert sent.text == 'Use ,drive &lt;categoria&gt; &amp; cia'


class TestDmAgentMode:
    @pytest.mark.anyio
    async def test_dm_without_command_triggers_agent(self, agent, handler, port, mocker, registry):
        strategy = make_strategy(mocker, messages=[_ok_message()])
        stub_registry(registry, strategy=strategy)
        executor = stub_agent(mocker, agent, returns_text=',d20')

        await handler.handle(port, make_update('me mande o g4 do Brasileirão'))

        executor.run.assert_called_once()
        call_data = executor.run.call_args.args[0]
        assert call_data.is_group is False
        port.send.assert_called()

    @pytest.mark.anyio
    async def test_dm_unknown_command_replied(self, agent, handler, port, mocker, registry):
        stub_registry(registry, strategy=None)
        stub_agent(mocker, agent, returns_text=',foo')

        await handler.handle(port, make_update('foo bar baz'))

        sent = port.send.call_args.args[0]
        assert sent.text == handler.UNKNOWN_COMMAND_MESSAGE


class TestGroupAgentMention:
    @pytest.mark.anyio
    async def test_group_without_mention_ignored(self, handler, port, mocker):
        await handler.handle(port, make_update('hello world', chat_type=ChatType.GROUP))

        port.send.assert_not_called()

    @pytest.mark.anyio
    async def test_group_with_mention_triggers_agent(self, agent, handler, port, mocker, registry):
        strategy = make_strategy(mocker, messages=[_ok_message()])
        stub_registry(registry, strategy=strategy)
        executor = stub_agent(mocker, agent, returns_text=',d20')

        await handler.handle(port, make_mention_update('@resenhazord_bot oi', mention_length=16))

        executor.run.assert_called_once()
        port.send.assert_called()


class TestRefusedSend:
    @pytest.mark.anyio
    async def test_a_public_command_still_answers_with_an_error(
        self, handler, port, mocker, registry
    ):
        stub_registry(registry, strategy=make_strategy(mocker, messages=[_ok_message()]))
        port.send.side_effect = [Forbidden('not enough rights'), '2']

        await handler.handle(port, make_update('/d20', chat_type=ChatType.GROUP))

        assert port.send.await_args.args[0].text == TelegramAgentRouter.GENERIC_ERROR_MESSAGE


class TestPrivateCommand:
    @pytest.mark.anyio
    async def test_the_reply_goes_to_the_person(self, handler, port, mocker, registry):
        strategy = make_strategy(mocker, messages=[_ok_message()], private=True)
        stub_registry(registry, strategy=strategy)

        await handler.handle(port, make_update('/login', chat_type=ChatType.GROUP))

        sent = [call.args[0] for call in port.send.await_args_list]
        assert [(reply.chat_id, reply.text) for reply in sent] == [(DEFAULT_USER_ID, 'pong')]

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        'failure',
        [
            (Forbidden("can't initiate conversation"), TelegramAgentRouter.START_FIRST_MESSAGE),
            (RuntimeError('boom'), TelegramAgentRouter.GENERIC_ERROR_MESSAGE),
        ],
    )
    async def test_an_undelivered_reply_is_explained_in_the_group_without_it(
        self, handler, port, mocker, registry, failure
    ):
        error, reply = failure
        stub_registry(
            registry, strategy=make_strategy(mocker, messages=[_ok_message()], private=True)
        )
        port.send.side_effect = [error, '2']

        await handler.handle(port, make_update('/login', chat_type=ChatType.GROUP))

        sent = port.send.await_args.args[0]
        assert (sent.chat_id, sent.text) == (DEFAULT_CHAT_ID, reply)


class TestGate:
    @pytest.fixture
    def route(self, mocker, port, core, mock_dev_list):
        async def _route(scope):
            strategy = make_strategy(mocker, messages=[_ok_message()], scope=scope)
            stub_registry(core.registry, strategy=strategy)
            stub_agent(mocker, core.agent, returns_text=',cmd')
            router = TelegramAgentRouter(TelegramResponseRenderer(), core, mock_dev_list)
            message = make_update('manda').message
            await router.route(port, message, message.chat, _data())
            return strategy

        return _route

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('scope', 'reply'),
        [(CommandScope.NSFW, 'neste chat'), (CommandScope.DEV, 'desenvolvedores')],
    )
    async def test_a_command_the_agent_picked_is_refused(self, route, port, core, scope, reply):
        core.config.is_enabled.return_value = False

        strategy = await route(scope)

        strategy.run.assert_not_awaited()
        assert reply in port.send.call_args.args[0].text

    @pytest.mark.anyio
    async def test_a_blocked_member_gets_no_reply(self, route, port, core):
        core.config.is_blocked.return_value = True

        strategy = await route(CommandScope.PUBLIC)

        strategy.run.assert_not_awaited()
        port.send.assert_not_awaited()


class TestIsAgentMention:
    def test_detects_mention_in_text(self, mocker):
        msg = mocker.MagicMock()
        msg.text = 'hello @resenhazord_bot'
        assert TelegramAgentRouter.is_agent_mention(msg, 'resenhazord_bot') is True

    def test_case_insensitive_mention(self, mocker):
        msg = mocker.MagicMock()
        msg.text = 'hello @RESENHAZORD_BOT'
        assert TelegramAgentRouter.is_agent_mention(msg, 'resenhazord_bot') is True

    def test_no_mention_returns_false(self, mocker):
        msg = mocker.MagicMock()
        msg.text = 'hello world'
        assert TelegramAgentRouter.is_agent_mention(msg, 'resenhazord_bot') is False

    def test_empty_text_returns_false(self, mocker):
        msg = mocker.MagicMock()
        msg.text = None
        assert TelegramAgentRouter.is_agent_mention(msg, 'resenhazord_bot') is False

    def test_empty_bot_username_returns_false(self, mocker):
        msg = mocker.MagicMock()
        msg.text = 'hello @bot'
        assert TelegramAgentRouter.is_agent_mention(msg, '') is False


class TestSafeReact:
    @pytest.mark.anyio
    async def test_reacts_successfully(self, port):
        await TelegramAgentRouter.safe_react(port, 123, 456)

        port.react.assert_called_once_with(123, 456, '\U0001f44d')

    @pytest.mark.anyio
    async def test_react_failure_is_swallowed(self, port):
        port.react.side_effect = Exception('react failed')

        await TelegramAgentRouter.safe_react(port, 123, 456)

        port.react.assert_called_once()


class TestRunAndReply:
    @pytest.mark.anyio
    async def test_bot_error_sends_user_message(self, mocker, port, core):
        renderer = mocker.MagicMock()
        renderer.render_many.return_value = []
        router = TelegramAgentRouter(renderer, core)
        strategy = make_strategy(mocker)
        strategy.run = mocker.AsyncMock(side_effect=BotError('custom error'))

        await router.run_and_reply(port, strategy, _data(), 123, 'cmd')

        sent = port.send.call_args.args[0]
        assert sent.text == 'custom error'

    @pytest.mark.anyio
    async def test_generic_error_sends_generic_message(self, mocker, port, core):
        renderer = mocker.MagicMock()
        router = TelegramAgentRouter(renderer, core)
        strategy = make_strategy(mocker)
        strategy.run = mocker.AsyncMock(side_effect=RuntimeError('boom'))

        await router.run_and_reply(port, strategy, _data(), 123, 'cmd')

        sent = port.send.call_args.args[0]
        assert sent.text == TelegramAgentRouter.GENERIC_ERROR_MESSAGE

    @pytest.mark.anyio
    async def test_empty_messages_sends_empty_reply(self, mocker, port, core):
        renderer = mocker.MagicMock()
        router = TelegramAgentRouter(renderer, core)
        strategy = make_strategy(mocker)
        strategy.run = mocker.AsyncMock(return_value=[])

        await router.run_and_reply(port, strategy, _data(), 123, 'cmd')

        sent = port.send.call_args.args[0]
        assert sent.text == TelegramAgentRouter.EMPTY_REPLY_MESSAGE

    @pytest.mark.anyio
    async def test_successful_run_sends_messages(self, mocker, port, core):
        renderer = mocker.MagicMock()
        outbound = mocker.MagicMock()
        renderer.render_many.return_value = [outbound]
        router = TelegramAgentRouter(renderer, core)
        strategy = make_strategy(mocker)
        strategy.run = mocker.AsyncMock(return_value=[_ok_message()])
        mocker.patch(
            'bot.adapters.telegram.agent_router.preprocess_for_telegram',
            mocker.AsyncMock(return_value=[_ok_message()]),
        )

        await router.run_and_reply(port, strategy, _data(), 123, 'cmd')

        port.send.assert_called()


class TestSendMessages:
    @pytest.mark.anyio
    async def test_send_failure_sends_error_and_returns(self, mocker, port, core):
        renderer = mocker.MagicMock()
        outbound = mocker.MagicMock()
        renderer.render_many.return_value = [outbound]
        router = TelegramAgentRouter(renderer, core)
        call_count = 0

        class SendFailedError(Exception):
            pass

        send_error = SendFailedError('send failed')

        def _send_side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise send_error

        port.send.side_effect = _send_side_effect
        mocker.patch(
            'bot.adapters.telegram.agent_router.preprocess_for_telegram',
            mocker.AsyncMock(return_value=[mocker.MagicMock()]),
        )

        await router._send_messages(port, [mocker.MagicMock()], 123, 'cmd')

        assert call_count == 2


class TestExecutionRecord:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.fixture
    def store(self):
        return ExecutionStore(FakeRedis())

    @pytest.mark.anyio
    async def test_a_reply_is_recorded_under_its_message_id(self, mocker, port, store, core):
        port.send.side_effect = ['501', '502']
        router = TelegramAgentRouter(TelegramResponseRenderer(), replace(core, executions=store))
        strategy = make_strategy(mocker)
        strategy.run = mocker.AsyncMock(return_value=[_ok_message()])

        await router.run_and_reply(port, strategy, _data(), 123, 'd20')

        record = await store.find(Platform.TELEGRAM, '123', '501')
        assert record['replies'] == {'501': 'pong'}

    @pytest.mark.anyio
    async def test_an_error_reply_is_recorded_too(self, mocker, port, store, core):
        port.send.side_effect = ['501']
        router = TelegramAgentRouter(TelegramResponseRenderer(), replace(core, executions=store))
        strategy = make_strategy(mocker)
        strategy.run = mocker.AsyncMock(side_effect=BotError('Moeda inválida'))

        await router.run_and_reply(port, strategy, _data(), 123, 'moeda')

        record = await store.find(Platform.TELEGRAM, '123', '501')
        assert record['replies'] == {'501': 'Moeda inválida'}

    @pytest.mark.anyio
    async def test_a_media_reply_is_remembered_by_its_kind(self, mocker, port, store, core):
        port.send.side_effect = ['501']
        router = TelegramAgentRouter(TelegramResponseRenderer(), replace(core, executions=store))
        strategy = make_strategy(mocker)
        image = BotMessage(jid='1', content=ImageContent(MediaUrl('https://x/y.png')))
        strategy.run = mocker.AsyncMock(return_value=[image])
        mocker.patch(
            'bot.adapters.telegram.agent_router.preprocess_for_telegram',
            mocker.AsyncMock(return_value=[image]),
        )

        await router.run_and_reply(port, strategy, _data(), 123, 'animal')

        record = await store.find(Platform.TELEGRAM, '123', '501')
        assert record['replies'] == {'501': 'photo'}
