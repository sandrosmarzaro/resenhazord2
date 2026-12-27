import pytest
from telegram import Bot
from telegram.error import BadRequest, RetryAfter, TimedOut

from bot.adapters.telegram.announcements import announce


@pytest.fixture
def bot(mocker):
    bot = mocker.create_autospec(Bot, instance=True)
    bot.send_message.return_value.message_id = 9
    return bot


class TestAnnounce:
    @pytest.mark.anyio
    async def test_sends_what_whatsapp_formats_as_telegram_shows_it(self, bot):
        assert await announce(bot, '-1', '*Novidade* <3', '3EB0A') == '9'

        bot.send_message.assert_awaited_once_with(
            chat_id=-1, text='<b>Novidade</b> &lt;3', parse_mode='HTML'
        )

    @pytest.mark.anyio
    @pytest.mark.parametrize('as_timedelta', ['', 'true'])
    async def test_waits_as_long_as_telegram_asks(self, bot, mocker, monkeypatch, as_timedelta):
        monkeypatch.setenv('PTB_TIMEDELTA', as_timedelta)
        sleep = mocker.patch('bot.adapters.telegram.announcements.asyncio.sleep')
        bot.send_message.side_effect = [RetryAfter(3), bot.send_message.return_value]

        assert await announce(bot, '-1', 'Oi', '3EB0A') == '9'

        sleep.assert_awaited_once_with(3)

    @pytest.mark.anyio
    async def test_a_broken_connection_may_have_delivered_it(self, bot):
        bot.send_message.side_effect = TimedOut

        with pytest.raises(TimeoutError):
            await announce(bot, '-1', 'Oi', '3EB0A')

    @pytest.mark.anyio
    async def test_a_refusal_did_not(self, bot):
        bot.send_message.side_effect = BadRequest('chat not found')

        with pytest.raises(BadRequest):
            await announce(bot, '-1', 'Oi', '3EB0A')
