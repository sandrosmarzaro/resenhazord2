import asyncio
from uuid import UUID

import pytest

from bot.application.announcements.announcement_pace import Pace, SessionLostError
from bot.application.announcements.announcement_route import AnnouncementRoute
from bot.application.announcements.announcer import Announcer, NotShownError
from bot.composition.announcements import announcement_stores
from bot.domain.models.chats.announcement import (
    Announcement,
    Attachment,
    Delivery,
    DeliveryStatus,
    PersonRefusedError,
    StopReason,
)
from bot.domain.models.command.config import Platform
from bot.infrastructure.announcements.delivery_log import SqlDeliveryLog
from bot.infrastructure.announcements.delivery_queue import SqlDeliveryQueue
from bot.ports.storage.announcement_ports import Deliveries

NEWS = UUID(int=7)
PHOTO = Attachment.of('foto.png', 'image/png', b'png')
ANNOUNCEMENT = Announcement(NEWS, 'Oi', (Platform.WHATSAPP,))


class Rows:
    """The waiting chats, taken one by one until the announcement stops."""

    QUEUE = ('next_retraction', 'next_announcement', 'claim')
    LOG = ('recover', 'finish')

    def __init__(self, chats):
        self.chats = list(chats)
        self.unwanted = []
        self.finished = []
        self.stopped = None
        self.empty = asyncio.Event()

    async def recover(self, _platform):
        self.empty.clear()

    async def next_retraction(self, _platform):
        if self.unwanted:
            return Delivery(UUID(int=2), NEWS, self.unwanted.pop(0), '', '3EB0A')
        return None

    async def attachment(self, _announcement):
        return PHOTO

    async def next_announcement(self, _platform):
        if self.chats and self.stopped is None:
            return NEWS
        self.empty.set()
        return None

    async def claim(self, _platform, message_id):
        chat = self.chats.pop(0)
        is_person = not chat.endswith('@g.us')
        return Delivery(UUID(int=1), NEWS, chat, 'Oi', message_id, is_person)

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
def retract(mocker):
    return mocker.AsyncMock()


@pytest.fixture
def start(mocker, pace, sender, retract, sleep):
    running = []

    async def start(rows, person=None):
        stores = mocker.create_autospec(announcement_stores())
        stores.ends.stop.side_effect = rows.stop
        stores.attachments.of.side_effect = rows.attachment
        deliveries = mocker.create_autospec(Deliveries(SqlDeliveryQueue(), SqlDeliveryLog()))
        for name in Rows.QUEUE:
            getattr(deliveries.queue, name).side_effect = getattr(rows, name)
        for name in Rows.LOG:
            getattr(deliveries.log, name).side_effect = getattr(rows, name)
        start.stores = stores
        announcer = Announcer(stores, deliveries, sleep)
        route = AnnouncementRoute(sender, person or sender, retract, pace)
        announcer.register(Platform.WHATSAPP, route)
        start.announcer = announcer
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
        chat, notice = sender.await_args_list[0].args
        assert (chat, notice.text, notice.attachment) == ('1@g.us', 'Oi', PHOTO)
        assert notice.message_id.startswith('3EB0')
        # The file is the same for every chat, so it is read once.
        start.stores.attachments.of.assert_awaited_once_with(NEWS)
        assert [call.args for call in sleep.await_args_list] == [(20.0,), (20.0,)]

    @pytest.mark.anyio
    async def test_waits_while_the_pace_holds_and_asks_again(self, start, pace, sleep):
        pace.hold.side_effect = [0.01, 0]
        rows = Rows(['1@g.us'])

        await start(rows)

        assert pace.hold.await_count == 2
        assert len(rows.finished) == 1

    @pytest.mark.anyio
    async def test_a_change_ends_the_wait_until_tomorrow(self, start, pace, sender):
        waiting = asyncio.Event()

        async def hold():
            waiting.set()
            return 3600.0

        pace.hold.side_effect = hold
        rows = Rows(['1@g.us'])
        starting = asyncio.create_task(start(rows))
        await asyncio.wait_for(waiting.wait(), 2)
        rows.stopped = ('owner', StopReason.PERSON)
        start.announcer.wake()

        await asyncio.wait_for(starting, 2)

        sender.assert_not_awaited()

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


class TestSubscriber:
    @pytest.mark.anyio
    async def test_gets_it_as_a_person(self, start, sender, mocker):
        person = mocker.AsyncMock(return_value='sent-2')

        await start(Rows(['1@g.us', '77@lid']), person)

        assert [call.args[0] for call in sender.await_args_list] == ['1@g.us']
        assert [call.args[0] for call in person.await_args_list] == ['77@lid']


class TestPersonRefusing:
    @pytest.mark.anyio
    async def test_does_not_stop_it_for_everyone(self, start, sender, mocker):
        people = [f'{number}@lid' for number in range(Announcer.MAX_FAILURES + 1)]
        rows = Rows([*people, '1@g.us'])

        await start(rows, mocker.AsyncMock(side_effect=PersonRefusedError))

        assert rows.stopped is None
        assert {status for _, status, *_ in rows.finished[:-1]} == {DeliveryStatus.FAILED}
        assert sender.await_args.args[0] == '1@g.us'

    @pytest.mark.anyio
    async def test_a_platform_failing_with_them_still_stops(self, start, mocker):
        rows = Rows([f'{number}@lid' for number in range(Announcer.MAX_FAILURES + 1)])

        await start(rows, mocker.AsyncMock(side_effect=OSError))

        assert rows.stopped == (Announcer.ACTOR, StopReason.FAILURES)


class TestRetract:
    @pytest.mark.anyio
    async def test_deletes_what_was_sent_before_sending_more(self, start, retract, sender, pace):
        rows = Rows(['3@g.us'])
        rows.unwanted = ['1@g.us', '2@g.us']
        retract.side_effect = [None, OSError]

        await start(rows)

        assert [call.args for call in retract.await_args_list] == [
            ('1@g.us', '3EB0A'),
            ('2@g.us', '3EB0A'),
        ]
        assert [finished[1:] for finished in rows.finished[:2]] == [
            (DeliveryStatus.RETRACTED, '3EB0A', None),
            (DeliveryStatus.KEPT, '3EB0A', 'OSError'),
        ]
        assert sender.await_args.args[0] == '3@g.us'


class TestAttachment:
    @pytest.mark.anyio
    async def test_no_chat_is_lost_when_it_can_not_be_read(self, start, sender, mocker):
        rows = Rows(['1@g.us'])
        mocker.patch.object(
            rows, 'attachment', mocker.AsyncMock(side_effect=[OSError, PHOTO]), create=True
        )

        await start(rows)

        assert [call.args[1].attachment for call in sender.await_args_list] == [PHOTO]


class TestSendTest:
    @pytest.mark.anyio
    async def test_goes_to_the_person_and_not_to_a_group(self, start, sender, mocker):
        person = mocker.AsyncMock(return_value='1')
        announcer = await start(Rows([]), person)

        await announcer.send_test(Platform.WHATSAPP, '55@s.whatsapp.net', ANNOUNCEMENT)

        chat, notice = person.await_args.args
        assert (chat, notice.text, notice.attachment) == ('55@s.whatsapp.net', 'Oi', PHOTO)
        sender.assert_not_awaited()

    @pytest.mark.anyio
    @pytest.mark.parametrize('platform', [Platform.WHATSAPP, Platform.DISCORD])
    async def test_tells_when_it_was_not_sent(self, start, mocker, platform):
        person = mocker.AsyncMock(side_effect=OSError)
        announcer = await start(Rows([]), person)

        with pytest.raises(NotShownError):
            await announcer.send_test(platform, '55', ANNOUNCEMENT)
