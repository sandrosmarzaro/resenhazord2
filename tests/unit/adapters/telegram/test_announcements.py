import pytest
from telegram import Bot
from telegram.error import BadRequest, Forbidden, RetryAfter, TimedOut

from bot.adapters.telegram.announcements import TelegramAnnouncements
from bot.domain.models.chats.announcement import Attachment, Notice, PersonRefusedError

OI = Notice('Oi', '3EB0A')


@pytest.fixture
def bot(mocker):
    bot = mocker.create_autospec(Bot, instance=True)
    bot.send_message.return_value.message_id = 9
    return bot


class TestAnnounce:
    @pytest.mark.anyio
    async def test_sends_what_whatsapp_formats_as_telegram_shows_it(self, bot):
        assert await TelegramAnnouncements(bot).send('-1', Notice('*Novidade* <3', '3EB0A')) == '9'

        bot.send_message.assert_awaited_once_with(
            chat_id=-1, text='<b>Novidade</b> &lt;3', parse_mode='HTML'
        )

    @pytest.mark.anyio
    @pytest.mark.parametrize('as_timedelta', ['', 'true'])
    async def test_waits_as_long_as_telegram_asks(self, bot, mocker, monkeypatch, as_timedelta):
        monkeypatch.setenv('PTB_TIMEDELTA', as_timedelta)
        sleep = mocker.patch('bot.adapters.telegram.announcements.asyncio.sleep')
        bot.send_message.side_effect = [RetryAfter(3), bot.send_message.return_value]

        assert await TelegramAnnouncements(bot).send('-1', OI) == '9'

        sleep.assert_awaited_once_with(3)

    @pytest.mark.anyio
    async def test_a_broken_connection_may_have_delivered_it(self, bot):
        bot.send_message.side_effect = TimedOut
        announcements = TelegramAnnouncements(bot)

        with pytest.raises(TimeoutError):
            await announcements.send('-1', OI)

    @pytest.mark.anyio
    async def test_tells_who_blocked_the_bot_from_a_failure(self, bot):
        bot.send_message.side_effect = Forbidden('bot was blocked by the user')
        announcements = TelegramAnnouncements(bot)

        with pytest.raises(PersonRefusedError):
            await announcements.send('42', OI)

    @pytest.mark.anyio
    async def test_a_refusal_did_not(self, bot):
        bot.send_message.side_effect = BadRequest('chat not found')
        announcements = TelegramAnnouncements(bot)

        with pytest.raises(BadRequest):
            await announcements.send('-1', OI)

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('mimetype', 'kind'),
        [
            ('image/png', 'photo'),
            ('video/mp4', 'video'),
            ('audio/mpeg', 'audio'),
            ('application/pdf', 'document'),
        ],
    )
    async def test_sends_the_attachment_with_the_text_under_it(self, bot, mimetype, kind):
        method = getattr(bot, f'send_{kind}')
        method.return_value.message_id = 9
        notice = Notice('*Oi*', '3EB0A', Attachment.of('arquivo', mimetype, b'data'))

        assert await TelegramAnnouncements(bot).send('-1', notice) == '9'

        sent = method.await_args.kwargs
        assert (sent['chat_id'], sent['caption']) == (-1, '<b>Oi</b>')
        assert sent[kind].filename == 'arquivo'


class TestRetract:
    @pytest.mark.anyio
    async def test_deletes_the_message(self, bot):
        await TelegramAnnouncements(bot).retract('-1', '9')

        bot.delete_message.assert_awaited_once_with(-1, 9)
