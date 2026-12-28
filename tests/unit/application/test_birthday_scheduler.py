import asyncio
from datetime import date, datetime

import pytest
from fakeredis.aioredis import FakeRedis
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from redis.asyncio import Redis

from bot.application.announcements.birthday_scheduler import BirthdayScheduler
from bot.data.bot.birthday_messages import DEFAULT_BIRTHDAY_MESSAGE
from bot.domain.constants import BR_TIMEZONE
from bot.domain.shared.work import Work
from bot.infrastructure.mongo.birthday_store import BirthdayCalendar

CHAT_JID = '120363044041082732@g.us'
OTHER_CHAT_JID = '120363099999999999@g.us'
ALICE = '5511999990001@s.whatsapp.net'
BOB = '123456789012345@lid'
TODAY = date(2026, 2, 21)
LATE_EVENING = datetime(2026, 2, 21, 23, 0, tzinfo=BR_TIMEZONE)
JUST_BEFORE_MIDNIGHT = datetime(2026, 2, 21, 23, 59, 59, tzinfo=BR_TIMEZONE)
JUST_AFTER_MIDNIGHT = datetime(2026, 2, 22, 0, 0, 1, tzinfo=BR_TIMEZONE)
SECONDS_IN_AN_HOUR = 3600


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def birthday_calendar(mocker):
    birthday_calendar = mocker.AsyncMock(spec=BirthdayCalendar)
    birthday_calendar.on.return_value = {CHAT_JID: [ALICE, BOB]}
    birthday_calendar.message_for.return_value = 'feliz aniversário cara'
    return birthday_calendar


@pytest.fixture
def scheduler(mock_whatsapp, birthday_calendar):
    return BirthdayScheduler(mock_whatsapp, FakeRedis(), birthday_calendar, lambda: LATE_EVENING)


@pytest.fixture
def sleep(mocker):
    # The first sleep ends the loop, so a test sees exactly one iteration.
    return mocker.patch(
        'bot.application.announcements.birthday_scheduler.asyncio.sleep',
        new_callable=mocker.AsyncMock,
        side_effect=asyncio.CancelledError,
    )


class TestCelebrate:
    @pytest.mark.anyio
    async def test_mentions_the_celebrants_above_the_group_text(self, scheduler, mock_whatsapp):
        await scheduler.celebrate(TODAY)

        mock_whatsapp.actions.send_message.assert_awaited_once_with(
            CHAT_JID,
            {
                'text': '🎂 @5511999990001 @123456789012345\n\nfeliz aniversário cara',
                'mentions': [ALICE, BOB],
            },
        )

    @pytest.mark.anyio
    async def test_falls_back_to_the_default_text(
        self, scheduler, birthday_calendar, mock_whatsapp
    ):
        birthday_calendar.message_for.return_value = None

        await scheduler.celebrate(TODAY)

        content = mock_whatsapp.actions.send_message.await_args.args[1]
        assert content['text'].endswith(DEFAULT_BIRTHDAY_MESSAGE)

    @pytest.mark.anyio
    async def test_greets_each_chat_once_a_day(self, scheduler, mock_whatsapp):
        await scheduler.celebrate(TODAY)
        await scheduler.celebrate(TODAY)

        assert mock_whatsapp.actions.send_message.await_count == 1

    @pytest.mark.anyio
    async def test_greets_again_on_another_day(self, scheduler, mock_whatsapp):
        await scheduler.celebrate(TODAY)
        await scheduler.celebrate(date(2027, 2, 21))

        assert mock_whatsapp.actions.send_message.await_count == 2

    @pytest.mark.anyio
    async def test_greets_without_redis(self, mock_whatsapp, birthday_calendar):
        scheduler = BirthdayScheduler(mock_whatsapp, None, birthday_calendar)

        await scheduler.celebrate(TODAY)

        assert mock_whatsapp.actions.send_message.await_count == 1

    @pytest.mark.anyio
    async def test_greets_when_redis_is_down(self, mock_whatsapp, birthday_calendar):
        redis = Redis.from_url('redis://127.0.0.1:1')
        scheduler = BirthdayScheduler(mock_whatsapp, redis, birthday_calendar)

        await scheduler.celebrate(TODAY)

        assert mock_whatsapp.actions.send_message.await_count == 1

    @pytest.mark.anyio
    async def test_one_failed_chat_still_greets_the_next(
        self, scheduler, birthday_calendar, mock_whatsapp
    ):
        birthday_calendar.on.return_value = {CHAT_JID: [ALICE], OTHER_CHAT_JID: [BOB]}
        mock_whatsapp.actions.send_message.side_effect = [RuntimeError('broker down'), {}]

        await scheduler.celebrate(TODAY)

        assert mock_whatsapp.actions.send_message.await_args.args[0] == OTHER_CHAT_JID

    @pytest.mark.anyio
    # A factory, not an instance: one built at collection would keep the greeted key
    # when the suite runs twice in one process, as mutmut does.
    @pytest.mark.parametrize('make_redis', [FakeRedis, lambda: None], ids=['redis', 'no_redis'])
    async def test_a_failed_send_is_retried_the_same_day(
        self, make_redis, mock_whatsapp, birthday_calendar, mocker
    ):
        scheduler = BirthdayScheduler(mock_whatsapp, make_redis(), birthday_calendar)
        mock_whatsapp.actions.send_message.side_effect = [RuntimeError('broker down'), {}]

        await scheduler.celebrate(TODAY)
        await scheduler.celebrate(TODAY)

        greeting = mocker.call(
            CHAT_JID,
            {
                'text': '🎂 @5511999990001 @123456789012345\n\nfeliz aniversário cara',
                'mentions': [ALICE, BOB],
            },
        )
        assert mock_whatsapp.actions.send_message.await_args_list == [greeting, greeting]


class TestRun:
    @pytest.mark.anyio
    async def test_celebrates_today_then_sleeps_until_midnight(
        self, scheduler, birthday_calendar, sleep
    ):
        with pytest.raises(asyncio.CancelledError):
            await scheduler.run()

        birthday_calendar.on.assert_awaited_once_with(TODAY)
        sleep.assert_awaited_once_with(SECONDS_IN_AN_HOUR)

    @pytest.mark.anyio
    async def test_a_failed_day_still_waits_for_the_next(self, scheduler, birthday_calendar, sleep):
        birthday_calendar.on.side_effect = RuntimeError('mongo down')

        with pytest.raises(asyncio.CancelledError):
            await scheduler.run()

        sleep.assert_awaited_once_with(SECONDS_IN_AN_HOUR)

    @pytest.mark.anyio
    async def test_a_celebration_past_midnight_goes_straight_to_the_new_day(
        self, mock_whatsapp, birthday_calendar, sleep, mocker
    ):
        clock = mocker.Mock(side_effect=[JUST_BEFORE_MIDNIGHT, JUST_AFTER_MIDNIGHT])
        scheduler = BirthdayScheduler(mock_whatsapp, FakeRedis(), birthday_calendar, clock)

        with pytest.raises(asyncio.CancelledError):
            await scheduler.run()

        sleep.assert_awaited_once_with(0)

    @pytest.mark.anyio
    async def test_each_celebration_is_its_own_fire_and_forget_trace(
        self, scheduler, sleep, mocker
    ):
        exporter = InMemorySpanExporter()
        provider = TracerProvider()
        provider.add_span_processor(SimpleSpanProcessor(exporter))
        mocker.patch.object(Work, '_TRACER', provider.get_tracer('test'))

        with pytest.raises(asyncio.CancelledError):
            await scheduler.run()

        [span] = exporter.get_finished_spans()
        assert span.name == 'birthday.celebrate'
        assert span.attributes['work.kind'] == 'fire_and_forget'
