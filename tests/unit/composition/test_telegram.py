import pytest

from bot.adapters.telegram.groups import group_name, groups, leave
from bot.application.chats.people import People
from bot.composition import telegram
from bot.composition.runtime import Runtime
from bot.domain.models.command.config import Platform
from bot.domain.models.people.member_session import MemberRole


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
        client = telegram_bot.return_value.client
        client.get_chat_member = mocker.AsyncMock(return_value=mocker.Mock(status='administrator'))
        platform, standing = core.roles.register.call_args.args
        assert platform is Platform.TELEGRAM
        assert await standing('-1', '42') is MemberRole.ADMIN
        [_, name] = core.group_names.register.call_args.args
        [_, lister, leaver] = chats.register.call_args.args
        assert [(one.func, one.args) for one in (name, lister, leaver)] == [
            (group_name, (client,)),
            (groups, (client,)),
            (leave, (client,)),
        ]
