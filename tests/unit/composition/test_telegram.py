import pytest

from bot.application.chats.people import People
from bot.composition import telegram
from bot.composition.runtime import Runtime
from bot.domain.models.command.config import Platform


class TestConnectTelegram:
    @pytest.mark.anyio
    async def test_starts_the_bot_and_hands_back_its_stop(self, settings, mocker):
        mocker.patch.object(settings, 'telegram_token', 'token')
        mocker.patch.object(settings, 'telegram_bot_username', 'resenhazord_bot')
        telegram_bot = mocker.patch.object(telegram, 'TelegramBot')
        telegram_bot.return_value.start = mocker.AsyncMock()

        core = mocker.Mock()

        chats = mocker.Mock()
        runtime = Runtime(core, People(), chats, mocker.Mock())

        shutdown = await telegram.connect_telegram(settings, runtime)

        telegram_bot.assert_called_once_with('token', 'resenhazord_bot', core, chats)
        telegram_bot.return_value.start.assert_awaited_once_with()
        assert shutdown == telegram_bot.return_value.stop
        core.roles.register.assert_called_once_with(
            Platform.TELEGRAM, telegram_bot.return_value.standing
        )
        core.group_names.register.assert_called_once_with(
            Platform.TELEGRAM, telegram_bot.return_value.group_name
        )
        chats.register.assert_called_once_with(
            Platform.TELEGRAM, telegram_bot.return_value.groups, telegram_bot.return_value.leave
        )
