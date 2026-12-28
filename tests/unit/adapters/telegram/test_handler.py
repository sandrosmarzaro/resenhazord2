import pytest
from telegram.constants import ChatType

from bot.adapters.telegram.agent_router import TelegramAgentRouter
from bot.adapters.telegram.handler import TelegramUpdateHandler
from bot.adapters.telegram.renderer import TelegramResponseRenderer
from bot.application.commands.command_gate import CommandGate
from bot.data.platform.telegram import ACK_REACTION
from bot.domain.constants import COMMAND_OFF_IN_CHAT
from bot.domain.exceptions import BotError
from bot.domain.models.chats.switches import Flag, Switches
from bot.domain.models.command.config import CommandScope, Platform
from bot.domain.models.contents.message import BotMessage
from bot.domain.models.contents.text_content import TextContent
from bot.infrastructure.mongo.dev_list_store import MongoDevCheck
from bot.ports.platform.telegram_port import TelegramKind
from tests.unit.adapters.telegram.conftest import (
    DEFAULT_BOT_USERNAME,
    DEFAULT_CHAT_ID,
    DEFAULT_USER_ID,
    make_mention_update,
    make_strategy,
    make_update,
    stub_registry,
)


def _ok_message() -> BotMessage:
    return BotMessage(jid='1', content=TextContent(text='pong'))


class TestDispatch:
    @pytest.mark.anyio
    async def test_runs_strategy_and_sends_outbounds(self, handler, port, mocker, registry):
        strategy = make_strategy(mocker, messages=[_ok_message()])
        stub_registry(registry, strategy=strategy)

        await handler.handle(port, make_update('/d20'))

        port.send_typing.assert_called_once_with(DEFAULT_CHAT_ID)
        port.react.assert_called_once_with(DEFAULT_CHAT_ID, 1, ACK_REACTION)
        assert any(
            call.args[0].kind == TelegramKind.TEXT and call.args[0].text == 'pong'
            for call in port.send.call_args_list
        )

    @pytest.mark.anyio
    async def test_react_failure_does_not_block_command(self, handler, port, mocker, registry):
        strategy = make_strategy(mocker, messages=[_ok_message()])
        stub_registry(registry, strategy=strategy)
        port.react.side_effect = RuntimeError('boom')

        await handler.handle(port, make_update('/d20'))

        data = strategy.run.call_args.args[0]
        assert data.platform == Platform.TELEGRAM
        assert data.jid == str(DEFAULT_CHAT_ID)
        assert data.text == ',d20'

    @pytest.mark.anyio
    async def test_unknown_command_does_not_react(self, handler, port, mocker, registry):
        stub_registry(registry, strategy=None)

        await handler.handle(port, make_update('/missing'))

        port.react.assert_not_called()

    @pytest.mark.anyio
    async def test_unknown_command_replies_not_recognized(self, handler, port, mocker, registry):
        stub_registry(registry, strategy=None)

        await handler.handle(port, make_update('/missing'))

        sent = port.send.call_args.args[0]
        assert sent.kind == TelegramKind.TEXT
        assert sent.text == handler.UNKNOWN_COMMAND_MESSAGE

    @pytest.mark.anyio
    async def test_rejection_text_is_escaped_for_html(self, handler, port, mocker, registry):
        stub_registry(registry, strategy=make_strategy(mocker))
        mocker.patch.object(CommandGate, 'rejection_text', return_value='Use <grupo> & cia')

        await handler.handle(port, make_update('/d20'))

        sent = port.send.call_args.args[0]
        assert sent.text == 'Use &lt;grupo&gt; &amp; cia'


class TestMentionStripping:
    @pytest.mark.anyio
    async def test_strips_own_bot_mention_in_group(self, handler, port, mocker, registry):
        strategy = make_strategy(mocker)
        registry = stub_registry(registry, strategy=strategy)

        await handler.handle(
            port, make_update('/d20@resenhazord_bot 2d6', chat_type=ChatType.GROUP)
        )

        assert registry.get_strategy.call_args.args[0] == ',d20 2d6'

    @pytest.mark.anyio
    async def test_foreign_bot_mention_preserved(self, handler, port, mocker, registry):
        strategy = make_strategy(mocker)
        registry = stub_registry(registry, strategy=strategy)

        await handler.handle(port, make_update('/d20@other_bot'))

        assert registry.get_strategy.call_args.args[0].startswith(',d20@other_bot')


class TestScopeAndAccess:
    @pytest.mark.anyio
    async def test_group_only_refused_in_dm(self, handler, port, mocker, registry):
        strategy = make_strategy(mocker, group_only=True)
        stub_registry(registry, strategy=strategy)

        await handler.handle(port, make_update('/groupcmd'))

        sent = port.send.call_args.args[0]
        assert sent.text == handler.GROUP_ONLY_MESSAGE

    @pytest.mark.anyio
    async def test_nsfw_runs_in_any_chat_where_config_enables_it(
        self, handler, port, mocker, registry
    ):
        strategy = make_strategy(
            mocker,
            scope=CommandScope.NSFW,
            messages=[BotMessage(jid='123', content=TextContent(text='ok'))],
        )
        stub_registry(registry, strategy=strategy)

        await handler.handle(port, make_update('/hentai', chat_id=123))

        strategy.run.assert_called_once()

    @pytest.mark.anyio
    async def test_nsfw_stays_off_where_config_has_not_enabled_it(
        self, handler, port, mocker, mock_config_service, registry
    ):
        strategy = make_strategy(mocker, scope=CommandScope.NSFW)
        stub_registry(registry, strategy=strategy)
        mock_config_service.is_enabled.return_value = False

        await handler.handle(port, make_update('/hentai', chat_id=123))

        strategy.run.assert_not_called()
        assert port.send.call_args.args[0].text == COMMAND_OFF_IN_CHAT


class TestErrorHandling:
    @pytest.mark.anyio
    async def test_bot_error_replies_user_message(self, handler, port, mocker, registry):
        strategy = make_strategy(mocker)
        strategy.run = mocker.AsyncMock(side_effect=BotError(user_message='oops'))
        stub_registry(registry, strategy=strategy)

        await handler.handle(port, make_update('/boom'))

        sent = port.send.call_args.args[0]
        assert sent.text == 'oops'

    @pytest.mark.anyio
    async def test_generic_exception_replies_generic_error(self, handler, port, mocker, registry):
        strategy = make_strategy(mocker)
        strategy.run = mocker.AsyncMock(side_effect=RuntimeError('boom'))
        stub_registry(registry, strategy=strategy)

        await handler.handle(port, make_update('/crash'))

        sent = port.send.call_args.args[0]
        assert sent.text == TelegramAgentRouter.GENERIC_ERROR_MESSAGE

    @pytest.mark.anyio
    async def test_empty_messages_replies_empty(self, handler, port, mocker, registry):
        strategy = make_strategy(mocker, messages=[])
        stub_registry(registry, strategy=strategy)

        await handler.handle(port, make_update('/silent'))

        sent = port.send.call_args.args[0]
        assert sent.text == TelegramAgentRouter.EMPTY_REPLY_MESSAGE

    @pytest.mark.anyio
    async def test_non_command_in_group_ignored(self, handler, port, mocker, registry):
        stub_registry(registry, strategy=None)

        await handler.handle(port, make_update('just some text', chat_type=ChatType.GROUP))

        port.send.assert_not_called()


class TestBlockedMember:
    @pytest.fixture
    def blocked_handler(self, core, mock_config_service, mock_dev_list):
        mock_config_service.is_blocked.return_value = True
        return TelegramUpdateHandler(
            bot_username=DEFAULT_BOT_USERNAME,
            router=TelegramAgentRouter(TelegramResponseRenderer(), core),
            core=core,
            dev_list=mock_dev_list,
        )

    @pytest.mark.anyio
    async def test_a_command_gets_no_reply(self, blocked_handler, port, mocker, registry):
        strategy = make_strategy(mocker, messages=[_ok_message()])
        stub_registry(registry, strategy=strategy)

        await blocked_handler.handle(port, make_update('/d20', chat_type=ChatType.GROUP))

        port.send.assert_not_called()
        strategy.run.assert_not_called()

    @pytest.mark.anyio
    async def test_a_mention_never_reaches_the_agent(
        self, blocked_handler, port, agent, mocker, registry
    ):
        stub_registry(registry, strategy=None)
        mention = f'@{DEFAULT_BOT_USERNAME}'

        await blocked_handler.handle(port, make_mention_update(f'{mention} oi', len(mention)))

        agent.run.assert_not_awaited()
        port.send.assert_not_called()


class TestAgentOff:
    @pytest.mark.anyio
    async def test_answers_the_reason_without_the_agent(
        self, handler, port, agent, registry, mock_config_service
    ):
        stub_registry(registry, strategy=None)
        off = Flag('agent', enabled=False, reason='Sem IA.')
        mock_config_service.switches.current = Switches((off,))
        mention = f'@{DEFAULT_BOT_USERNAME}'

        await handler.handle(port, make_mention_update(f'{mention} oi', len(mention)))

        assert port.send.await_args.args[0].text == 'Sem IA.'
        agent.run.assert_not_called()


class TestPerGroupConfig:
    @pytest.mark.anyio
    async def test_disabled_in_chat_replies_and_skips(
        self, handler, port, mocker, mock_config_service, registry
    ):
        mock_config_service.is_enabled.return_value = False
        strategy = make_strategy(mocker, messages=[_ok_message()])
        stub_registry(registry, strategy=strategy)

        await handler.handle(port, make_update('/d20'))

        sent = port.send.call_args.args[0]
        assert sent.kind == TelegramKind.TEXT
        assert sent.text == COMMAND_OFF_IN_CHAT
        strategy.run.assert_not_called()
        port.react.assert_not_called()

    @pytest.mark.anyio
    async def test_admin_scope_stamps_is_admin_in_group(self, handler, port, mocker, registry):
        port.members.is_admin.return_value = True
        strategy = make_strategy(mocker, messages=[_ok_message()], scope=CommandScope.ADMIN)
        stub_registry(registry, strategy=strategy)

        await handler.handle(port, make_update('/config', chat_type=ChatType.GROUP))

        port.members.is_admin.assert_awaited_once_with(DEFAULT_CHAT_ID, DEFAULT_USER_ID)
        assert strategy.run.call_args.args[0].is_admin is True

    @pytest.mark.anyio
    async def test_caps_reply_media_at_the_bot_apis_upload_limit(
        self, handler, port, mocker, registry
    ):
        strategy = make_strategy(mocker, messages=[_ok_message()])
        stub_registry(registry, strategy=strategy)

        await handler.handle(port, make_update('/dl https://x.com/a/status/1'))

        sent = strategy.run.call_args.args[0]
        assert sent.reply_media_max_bytes == TelegramUpdateHandler.UPLOAD_MAX_BYTES

    @pytest.mark.anyio
    async def test_non_admin_scope_skips_admin_lookup(self, handler, port, mocker, registry):
        strategy = make_strategy(mocker, messages=[_ok_message()], scope=CommandScope.PUBLIC)
        stub_registry(registry, strategy=strategy)

        await handler.handle(port, make_update('/d20', chat_type=ChatType.GROUP))

        port.members.is_admin.assert_not_called()
        assert strategy.run.call_args.args[0].is_admin is None


class TestScopeGating:
    DEV_ONLY = 'Esse comando é apenas para desenvolvedores. 🛠️'
    DISABLED = 'Esse comando está desativado. 🚫'

    @pytest.mark.anyio
    async def test_refuses_a_dev_command_to_a_non_dev(self, handler, port, mocker, registry):
        mocker.patch.object(MongoDevCheck, 'is_dev', mocker.AsyncMock(return_value=False))
        strategy = make_strategy(mocker, scope=CommandScope.DEV)
        stub_registry(registry, strategy=strategy)

        await handler.handle(port, make_update('/dev add 5511999999999'))

        strategy.run.assert_not_called()
        assert port.send.call_args.args[0].text == self.DEV_ONLY

    @pytest.mark.anyio
    async def test_refuses_a_disabled_command(self, handler, port, mocker, registry):
        strategy = make_strategy(mocker, scope=CommandScope.DISABLED)
        stub_registry(registry, strategy=strategy)

        await handler.handle(port, make_update('/d20'))

        strategy.run.assert_not_called()
        assert port.send.call_args.args[0].text == self.DISABLED

    @pytest.mark.anyio
    async def test_refuses_a_user_whose_id_matches_a_whatsapp_dev(
        self, handler, port, mocker, registry
    ):
        whatsapp_dev = f'{DEFAULT_USER_ID}@s.whatsapp.net'
        collection = mocker.MagicMock()
        collection.find_one = mocker.AsyncMock(
            side_effect=lambda query: (
                {'_id': whatsapp_dev} if whatsapp_dev in query['$or'][0]['_id']['$in'] else None
            )
        )
        mocker.patch(
            'bot.infrastructure.mongo.mongodb.MongoDBConnection.collection', return_value=collection
        )
        strategy = make_strategy(mocker, scope=CommandScope.DEV)
        stub_registry(registry, strategy=strategy)

        await handler.handle(port, make_update('/dev list'))

        strategy.run.assert_not_called()
        assert port.send.call_args.args[0].text == self.DEV_ONLY


class TestQuotedReply:
    @pytest.mark.anyio
    async def test_a_command_replying_to_a_message_carries_its_id_and_text(
        self, handler, port, mocker, registry
    ):
        strategy = make_strategy(mocker, messages=[_ok_message()])
        stub_registry(registry, strategy=strategy)
        quoted = make_update('¥1 = R$0,03').message
        quoted._unfreeze()
        quoted.message_id = 77
        quoted._freeze()

        await handler.handle(port, make_update('/bug veio errado', reply_to=quoted))

        data = strategy.run.call_args.args[0]
        assert (data.quoted_message_id, data.quoted_text) == ('77', '¥1 = R$0,03')

    @pytest.mark.anyio
    async def test_a_command_without_a_reply_has_no_quote(self, handler, port, mocker, registry):
        strategy = make_strategy(mocker, messages=[_ok_message()])
        stub_registry(registry, strategy=strategy)

        await handler.handle(port, make_update('/bug'))

        assert strategy.run.call_args.args[0].quoted_message_id is None
