import logging
from typing import Any, cast
from unittest.mock import patch

import pytest
from telegram.error import InvalidToken, NetworkError, RetryAfter, TelegramError
from telegram.ext import ChatMemberHandler

from bot.adapters.telegram.bot import TelegramBot
from bot.data.platform.telegram import NAME_MAX_LENGTH
from bot.domain.models.chats.announcement import Notice
from bot.domain.models.command.config import CommandScope, Platform
from bot.domain.models.people.member_session import MemberRole
from bot.domain.shared.command_registry import CommandRegistry
from bot.infrastructure.platform.platform_supervisor import PlatformAuthenticationError
from tests.unit.adapters.telegram.conftest import FakeCommand

FAKE_TOKEN = 'x' * 10


def _make_bot(mocker, commands=()):
    mocker.patch('bot.adapters.telegram.bot.Application.builder')
    registry = CommandRegistry()
    for command in commands:
        registry.register(command)
    bot = TelegramBot(
        token=FAKE_TOKEN,
        bot_username='resenhazord_bot',
        core=mocker.Mock(registry=registry),
        chats=mocker.Mock(),
    )
    bot._app = mocker.MagicMock()
    bot._app.bot = mocker.AsyncMock()
    return bot


class TestNormalizeName:
    def test_lowercase_ascii(self):
        assert TelegramBot._normalize_name('Hello') == 'hello'

    def test_strips_accents(self):
        assert TelegramBot._normalize_name('horóscopo') == 'horoscopo'

    def test_replaces_spaces_and_hyphens_with_underscore(self):
        assert TelegramBot._normalize_name('clash-royale') == 'clash_royale'
        assert TelegramBot._normalize_name('my command') == 'my_command'

    def test_drops_other_chars(self):
        assert TelegramBot._normalize_name('hi!@#') == 'hi'

    def test_caps_length(self):
        result = TelegramBot._normalize_name('a' * 50)
        assert len(result) == NAME_MAX_LENGTH


class TestIsMenuEligible:
    @pytest.mark.parametrize('scope', [CommandScope.PUBLIC, CommandScope.ADMIN, CommandScope.NSFW])
    def test_accepts_what_a_chat_can_run(self, scope):
        cmd = FakeCommand('ok', platforms=[Platform.TELEGRAM], scope=scope)
        assert TelegramBot._is_menu_eligible(cmd) is True

    def test_rejects_non_telegram_platform(self):
        cmd = FakeCommand('ok', platforms=[Platform.DISCORD])
        assert TelegramBot._is_menu_eligible(cmd) is False

    def test_rejects_dev_commands(self):
        cmd = FakeCommand('ok', platforms=[Platform.TELEGRAM], scope=CommandScope.DEV)
        assert TelegramBot._is_menu_eligible(cmd) is False


class TestStartStop:
    @pytest.mark.anyio
    async def test_start_reports_a_rejected_token_as_authentication_error(self, mocker):
        bot = _make_bot(mocker)
        bot._app.initialize = mocker.AsyncMock(side_effect=InvalidToken())

        with pytest.raises(PlatformAuthenticationError):
            await bot.start()

    @pytest.mark.anyio
    async def test_start_registers_handlers_and_polls(self, mocker):
        bot = _make_bot(mocker, [FakeCommand('oi', platforms=[Platform.TELEGRAM])])
        bot._app.initialize = mocker.AsyncMock()
        bot._app.start = mocker.AsyncMock()
        updater_mock = mocker.MagicMock()
        updater_mock.start_polling = mocker.AsyncMock()
        bot._app.updater = updater_mock
        bot._publish_command_menu = mocker.AsyncMock()

        await bot.start()

        cast('Any', bot._app.initialize).assert_called_once()
        cast('Any', bot._app.start).assert_called_once()
        cast('Any', updater_mock.start_polling).assert_called_once()

    @pytest.mark.anyio
    async def test_start_registers_error_handler(self, mocker):
        bot = _make_bot(mocker)
        bot._app.initialize = mocker.AsyncMock()
        bot._app.start = mocker.AsyncMock()
        bot._app.updater = None
        bot._publish_command_menu = mocker.AsyncMock()

        await bot.start()

        cast('Any', bot._app.add_error_handler).assert_called_once_with(bot._handle_error)

    @pytest.mark.anyio
    async def test_start_suppresses_updater_logger(self, mocker):
        mock_logger = mocker.MagicMock()
        bot = _make_bot(mocker)
        bot._app.initialize = mocker.AsyncMock()
        bot._app.start = mocker.AsyncMock()
        bot._app.updater = None
        bot._publish_command_menu = mocker.AsyncMock()

        with patch('bot.adapters.telegram.bot._UPDATER_LOGGER', mock_logger):
            await bot.start()

        mock_logger.setLevel.assert_called_once_with(logging.CRITICAL)

    @pytest.mark.anyio
    async def test_start_without_updater_skips_polling(self, mocker):
        bot = _make_bot(mocker)
        bot._app.initialize = mocker.AsyncMock()
        bot._app.start = mocker.AsyncMock()
        bot._app.updater = None
        bot._publish_command_menu = mocker.AsyncMock()

        await bot.start()

        cast('Any', bot._app.initialize).assert_called_once()

    @pytest.mark.anyio
    async def test_stop_shuts_down_app(self, mocker):
        bot = _make_bot(mocker)
        bot._app.stop = mocker.AsyncMock()
        bot._app.shutdown = mocker.AsyncMock()
        updater_mock = mocker.MagicMock()
        updater_mock.stop = mocker.AsyncMock()
        bot._app.updater = updater_mock

        await bot.stop()

        cast('Any', updater_mock.stop).assert_called_once()
        cast('Any', bot._app.stop).assert_called_once()
        cast('Any', bot._app.shutdown).assert_called_once()

    @pytest.mark.anyio
    async def test_stop_without_updater(self, mocker):
        bot = _make_bot(mocker)
        bot._app.stop = mocker.AsyncMock()
        bot._app.shutdown = mocker.AsyncMock()
        bot._app.updater = None

        await bot.stop()

        cast('Any', bot._app.stop).assert_called_once()

    @pytest.mark.anyio
    async def test_stop_restores_updater_logger_level(self, mocker):
        mock_logger = mocker.MagicMock()
        bot = _make_bot(mocker)
        bot._app.stop = mocker.AsyncMock()
        bot._app.shutdown = mocker.AsyncMock()
        bot._app.updater = None

        with patch('bot.adapters.telegram.bot._UPDATER_LOGGER', mock_logger):
            await bot.stop()

        mock_logger.setLevel.assert_called_once_with(bot._original_updater_level)


class TestRegisterHandlers:
    @pytest.mark.anyio
    async def test_registers_telegram_commands(self, mocker):
        commands = [
            FakeCommand('oi', platforms=[Platform.TELEGRAM]),
            FakeCommand('skip', platforms=[Platform.DISCORD]),
        ]
        bot = _make_bot(mocker, commands)

        bot._register_handlers()

        add_handler_calls = cast('Any', bot._app.add_handler).call_args_list
        command_handlers = [c for c in add_handler_calls if c.args[0]]
        assert len(command_handlers) >= 2

    @pytest.mark.anyio
    async def test_registers_aliases(self, mocker):
        commands = [FakeCommand('oi', platforms=[Platform.TELEGRAM], aliases=['ola', 'hi'])]
        bot = _make_bot(mocker, commands)

        bot._register_handlers()

        assert bot._handler._name_map.get('ola') == ',ola'
        assert bot._handler._name_map.get('hi') == ',hi'

    @pytest.mark.anyio
    async def test_registers_start_alias_when_menu_exists(self, mocker):
        menu_cmd = FakeCommand('menu', platforms=[Platform.TELEGRAM])
        bot = _make_bot(mocker, [menu_cmd])

        bot._register_handlers()

        assert bot._handler._name_map.get('start') == ',menu'

    @pytest.mark.anyio
    async def test_skips_start_alias_when_menu_not_telegram(self, mocker):
        menu_cmd = FakeCommand('menu', platforms=[Platform.DISCORD])
        bot = _make_bot(mocker, [menu_cmd])

        bot._register_handlers()

        assert 'start' not in bot._handler._name_map

    @pytest.mark.anyio
    async def test_skips_start_alias_when_no_menu_command(self, mocker):
        bot = _make_bot(mocker, [])

        bot._register_handlers()

        assert 'start' not in bot._handler._name_map


class TestRegisterJoinHandler:
    @pytest.mark.anyio
    async def test_routes_bot_membership_changes_to_the_join_handler(self, mocker):
        bot = _make_bot(mocker, [])
        handle = mocker.patch.object(bot._join_handler, 'handle', mocker.AsyncMock())
        bot._register_handlers()
        add_handler_calls = cast('Any', bot._app.add_handler).call_args_list
        [member_handler] = [
            c.args[0] for c in add_handler_calls if isinstance(c.args[0], ChatMemberHandler)
        ]
        update = mocker.MagicMock()

        await member_handler.callback(update, mocker.MagicMock())

        assert member_handler.chat_member_types == ChatMemberHandler.MY_CHAT_MEMBER
        assert handle.await_args.args[1] is update


class TestMakeCallback:
    @pytest.mark.anyio
    async def test_callback_delegates_to_handler(self, mocker):
        bot = _make_bot(mocker)
        handle_mock = mocker.patch.object(bot._handler, 'handle', mocker.AsyncMock())

        callback = bot._make_callback(bot._handler.handle)
        fake_update = mocker.MagicMock()
        fake_context = mocker.MagicMock()
        fake_context.bot = mocker.MagicMock()

        await callback(fake_update, fake_context)

        handle_mock.assert_called_once()


class TestPublishCommandMenu:
    @pytest.fixture
    def commands(self):
        return [
            FakeCommand('oi', platforms=[Platform.TELEGRAM]),
            FakeCommand('hentai', platforms=[Platform.TELEGRAM], scope=CommandScope.NSFW),
            FakeCommand('config', platforms=[Platform.TELEGRAM], scope=CommandScope.ADMIN),
            FakeCommand('dev', platforms=[Platform.TELEGRAM], scope=CommandScope.DEV),
            FakeCommand('off', platforms=[Platform.DISCORD]),
        ]

    @pytest.mark.anyio
    async def test_publishes_every_command_a_chat_can_run(self, commands, mocker):
        bot = _make_bot(mocker, commands)

        await bot._publish_command_menu()

        bot._app.bot.set_my_commands.assert_called_once()
        published = bot._app.bot.set_my_commands.call_args.args[0]
        assert [c.command for c in published] == ['oi', 'hentai', 'config']

    @pytest.mark.anyio
    async def test_publishes_one_entry_per_command_without_aliases(self, mocker):
        commands = [
            FakeCommand(
                'figurinha',
                platforms=[Platform.TELEGRAM],
                aliases=['fig', 'sticker'],
                description='gera sticker',
            ),
        ]
        bot = _make_bot(mocker, commands)

        await bot._publish_command_menu()

        published = bot._app.bot.set_my_commands.call_args.args[0]
        assert [(c.command, c.description) for c in published] == [('figurinha', 'gera sticker')]

    @pytest.mark.anyio
    async def test_api_failure_is_logged_and_swallowed(self, commands, mocker):
        bot = _make_bot(mocker, commands)
        bot._app.bot.set_my_commands.side_effect = TelegramError('rate limited')

        await bot._publish_command_menu()

        bot._app.bot.set_my_commands.assert_called_once()


class TestErrorHandler:
    @pytest.mark.anyio
    async def test_network_error_logged_as_warning_not_captured(self, mocker):
        bot = _make_bot(mocker)
        mock_logger = mocker.patch('bot.adapters.telegram.bot.logger')
        capture = mocker.patch('bot.adapters.telegram.bot.sentry_sdk.capture_exception')
        context = mocker.MagicMock()
        context.error = NetworkError('[Errno -3] Try again')

        await bot._handle_error(object(), context)

        mock_logger.warning.assert_called_once_with(
            'telegram_transient_error',
            error='[Errno -3] Try again',
        )
        mock_logger.exception.assert_not_called()
        capture.assert_not_called()

    @pytest.mark.anyio
    async def test_retry_after_logged_as_warning_not_captured(self, mocker):
        bot = _make_bot(mocker)
        mock_logger = mocker.patch('bot.adapters.telegram.bot.logger')
        capture = mocker.patch('bot.adapters.telegram.bot.sentry_sdk.capture_exception')
        context = mocker.MagicMock()
        context.error = RetryAfter(retry_after=30)

        await bot._handle_error(object(), context)

        mock_logger.warning.assert_called_once()
        mock_logger.exception.assert_not_called()
        capture.assert_not_called()

    @pytest.mark.anyio
    async def test_non_transient_error_logged_and_captured(self, mocker):
        bot = _make_bot(mocker)
        mock_logger = mocker.patch('bot.adapters.telegram.bot.logger')
        capture = mocker.patch('bot.adapters.telegram.bot.sentry_sdk.capture_exception')
        context = mocker.MagicMock()
        error = RuntimeError('oops')
        context.error = error

        await bot._handle_error(object(), context)

        mock_logger.error.assert_called_once_with(
            'telegram_unexpected_error',
            error='oops',
        )
        capture.assert_called_once_with(error)

    @pytest.mark.anyio
    async def test_none_error_logged_as_warning(self, mocker):
        bot = _make_bot(mocker)
        mock_logger = mocker.patch('bot.adapters.telegram.bot.logger')
        capture = mocker.patch('bot.adapters.telegram.bot.sentry_sdk.capture_exception')
        context = mocker.MagicMock()
        context.error = None

        await bot._handle_error(object(), context)

        mock_logger.warning.assert_called_once_with('telegram_error_missing')
        mock_logger.exception.assert_not_called()
        capture.assert_not_called()


class TestStanding:
    @pytest.mark.anyio
    async def test_looks_the_person_up_through_its_adapter(self, mocker):
        adapter = mocker.patch('bot.adapters.telegram.bot.TelegramBotAdapter')
        adapter.return_value.standing = mocker.AsyncMock(return_value=MemberRole.ADMIN)
        bot = _make_bot(mocker)

        assert await bot.standing('-100', '42') is MemberRole.ADMIN
        adapter.assert_called_once_with(bot._app.bot)
        adapter.return_value.standing.assert_awaited_once_with('-100', '42')

    @pytest.mark.anyio
    async def test_names_a_group_by_its_title(self, mocker):
        bot = _make_bot(mocker)
        bot._app.bot.get_chat = mocker.AsyncMock(return_value=mocker.Mock(title='Resenha'))

        assert await bot.group_name('-100') == 'Resenha'
        bot._app.bot.get_chat.assert_awaited_once_with(-100)

    @pytest.mark.anyio
    async def test_lists_and_leaves_groups_with_its_own_bot(self, mocker):
        lister = mocker.patch('bot.adapters.telegram.bot.groups', mocker.AsyncMock())
        lister.return_value = {'-100': 'Resenha'}
        bot = _make_bot(mocker)

        assert await bot.groups(['-100']) == {'-100': 'Resenha'}
        await bot.leave('-100')

        lister.assert_awaited_once_with(bot._app.bot, ['-100'])
        bot._app.bot.leave_chat.assert_awaited_once_with(-100)


class TestAnnouncements:
    @pytest.mark.anyio
    async def test_are_sent_by_this_bot(self, mocker):
        bot = _make_bot(mocker)
        bot._app.bot.send_message.return_value.message_id = 9

        assert await bot.announcements().send('-1', Notice('Oi', '3EB0A')) == '9'
