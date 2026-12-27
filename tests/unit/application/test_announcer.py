import asyncio
from uuid import UUID

import pytest

from bot.application.announcement_pace import Pace, SessionLostError
from bot.application.announcer import AnnouncementRoute, Announcer, NotShownError
from bot.domain.commands.base import Platform
from bot.domain.models.announcement import Delivery, DeliveryStatus, StopReason
from bot.infrastructure.announcement_store import SqlAnnouncementStore
from bot.infrastructure.delivery_store import SqlDeliveryStore

NEWS = UUID(int=7)


class Rows:
    """The waiting chats, taken one by one until the announcement stops."""

    def __init__(self, chats):
        self.chats = list(chats)
        self.finished = []
        self.stopped = None
        self.empty = asyncio.Event()

    async def recover(self, _platform):
        self.empty.clear()

    async def next_announcement(self, _platform):
        if self.chats and self.stopped is None:
            return NEWS
        self.empty.set()
        return None

    async def claim(self, _platform, message_id):
        return Delivery(UUID(int=1), NEWS, self.chats.pop(0), 'Oi', message_id)

    async def finish(self, delivery, status, *, message_id, error):
        self.finished.append((delivery.chat, status, message_id, error))

    async def stop(self, actor, _announcement, reason):
        self.stopped = (actor, reason)


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def pace(mocker):
    pace = mocker.create_autospec(Pace, instance=True)
    pace.hold.return_value = 0
    pace.pause.return_value = 20.0
    return pace


@pytest.fixture
def sender(mocker):
    return mocker.AsyncMock(return_value='sent-1')


@pytest.fixture
def sleep(mocker):
    return mocker.AsyncMock()


@pytest.fixture
def start(mocker, pace, sender, sleep):
    running = []

    async def start(rows, person=None):
        announcements = mocker.create_autospec(SqlAnnouncementStore, instance=True)
        announcements.stop.side_effect = rows.stop
        deliveries = mocker.create_autospec(SqlDeliveryStore, instance=True)
        for name in ('recover', 'next_announcement', 'claim', 'finish'):
            getattr(deliveries, name).side_effect = getattr(rows, name)
        announcer = Announcer(announcements, deliveries, sleep)
        announcer.register(Platform.WHATSAPP, AnnouncementRoute(sender, person or sender, pace))
        running.append(asyncio.create_task(announcer.run()))
        await asyncio.wait_for(rows.empty.wait(), 2)
        return announcer

    yield start
    for task in running:
        task.cancel()


class TestRun:
    @pytest.mark.anyio
    async def test_sends_to_each_chat_and_rests_between_them(self, start, sender, sleep):
        rows = Rows(['1@g.us', '2@g.us'])

        await start(rows)

        assert rows.finished == [
            ('1@g.us', DeliveryStatus.SENT, 'sent-1', None),
            ('2@g.us', DeliveryStatus.SENT, 'sent-1', None),
        ]
        chat, text, message_id = sender.await_args_list[0].args
        assert (chat, text) == ('1@g.us', 'Oi')
        assert message_id.startswith('3EB0')
        assert [call.args for call in sleep.await_args_list] == [(20.0,), (20.0,)]

    @pytest.mark.anyio
    async def test_waits_while_the_pace_holds_and_asks_again(self, start, pace, sleep):
        pace.hold.side_effect = [3600.0, 0]
        rows = Rows(['1@g.us'])

        await start(rows)

        assert [call.args for call in sleep.await_args_list] == [(3600.0,), (20.0,)]
        assert len(rows.finished) == 1

    @pytest.mark.anyio
    async def test_a_lost_session_stops_it_with_nothing_sent(self, start, pace, sender):
        pace.hold.side_effect = SessionLostError
        rows = Rows(['1@g.us'])

        await start(rows)

        assert rows.stopped == ('bot', StopReason.SESSION_LOST)
        sender.assert_not_awaited()

    @pytest.mark.anyio
    async def test_five_failures_in_a_row_stop_it(self, start, sender):
        sender.side_effect = [ValueError] * 4 + ['ok'] + [ValueError] * 5
        rows = Rows([str(number) for number in range(12)])

        await start(rows)

        assert rows.stopped == ('bot', StopReason.FAILURES)
        assert len(rows.finished) == 10
        _, status, _, error = rows.finished[-1]
        assert (status, error) == (DeliveryStatus.FAILED, 'ValueError')

    @pytest.mark.anyio
    async def test_a_send_that_may_have_arrived_is_unknown(self, start, sender):
        sender.side_effect = TimeoutError
        rows = Rows(['1@g.us'])

        await start(rows)

        [(_, status, message_id, error)] = rows.finished
        assert (status, error) == (DeliveryStatus.UNKNOWN, 'TimeoutError')
        assert message_id.startswith('3EB0')

    @pytest.mark.anyio
    async def test_a_chat_that_gave_up_meanwhile_is_not_sent(self, start, sender, mocker):
        rows = Rows(['1@g.us'])

        async def claim(_platform, _message_id):
            rows.chats.clear()

        mocker.patch.object(rows, 'claim', claim)

        await start(rows)

        sender.assert_not_awaited()

    @pytest.mark.anyio
    async def test_tries_again_after_the_database_comes_back(self, start, sleep, mocker):
        rows = Rows(['1@g.us'])
        mocker.patch.object(rows, 'recover', mocker.AsyncMock(side_effect=[OSError, None]))

        await start(rows)

        assert sleep.await_args_list[0].args == (Announcer.RETRY_SECONDS,)
        assert len(rows.finished) == 1

    @pytest.mark.anyio
    async def test_waking_it_finds_what_came_later(self, start):
        rows = Rows([])
        announcer = await start(rows)
        rows.empty.clear()
        rows.chats.append('1@g.us')

        announcer.wake()
        await asyncio.wait_for(rows.empty.wait(), 2)

        assert len(rows.finished) == 1


class TestSendTest:
    @pytest.mark.anyio
    async def test_goes_to_the_person_and_not_to_a_group(self, start, sender, mocker):
        person = mocker.AsyncMock(return_value='1')
        announcer = await start(Rows([]), person)

        await announcer.send_test(Platform.WHATSAPP, '55@s.whatsapp.net', 'Oi')

        assert person.await_args.args[:2] == ('55@s.whatsapp.net', 'Oi')
        sender.assert_not_awaited()

    @pytest.mark.anyio
    @pytest.mark.parametrize('platform', [Platform.WHATSAPP, Platform.DISCORD])
    async def test_tells_when_it_was_not_sent(self, start, mocker, platform):
        person = mocker.AsyncMock(side_effect=OSError)
        announcer = await start(Rows([]), person)

        with pytest.raises(NotShownError):
            await announcer.send_test(platform, '55', 'Oi')
