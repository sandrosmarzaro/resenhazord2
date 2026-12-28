import asyncio

import pytest
from fakeredis.aioredis import FakeRedis
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError
from structlog.testing import capture_logs

from bot.application.commands.away_notices import AwayNotices
from bot.application.commands.bot_switches import BotSwitches
from bot.domain.models.chats.switches import Flag, Maintenance, Switches
from bot.infrastructure.database.switch_store import SqlSwitchStore
from tests.factories.command_data import GroupCommandDataFactory

OFF = Flag('short', enabled=False)
LOADED = Switches((OFF,))


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def store(mocker):
    store = mocker.create_autospec(SqlSwitchStore, instance=True)
    store.load.return_value = LOADED
    return store


@pytest.fixture
def switches(store):
    return BotSwitches(store)


class TestApply:
    @pytest.mark.anyio
    @pytest.mark.parametrize('existed', [True, False])
    async def test_a_change_takes_effect_and_gives_its_answer(self, switches, mocker, existed):
        change = mocker.AsyncMock(return_value=existed)

        answer = await switches.apply(change())

        assert answer is existed
        assert switches.current == LOADED

    @pytest.mark.anyio
    async def test_a_reload_from_before_the_change_does_not_undo_it(self, switches, store):
        reading, release = asyncio.Event(), asyncio.Event()

        async def load():
            if reading.is_set():
                return LOADED
            reading.set()
            await release.wait()
            return Switches()

        store.load.side_effect = load
        old = asyncio.create_task(switches.reload())
        await reading.wait()
        change = asyncio.create_task(switches.apply(store.set_maintenance('owner', Maintenance())))
        release.set()
        await asyncio.gather(old, change)

        assert switches.current == LOADED


class TestOutage:
    @pytest.mark.anyio
    @pytest.mark.parametrize('error', [SQLAlchemyError(), OSError()])
    async def test_keeps_the_last_copy(self, switches, store, error):
        await switches.reload()
        store.load.side_effect = error

        with capture_logs() as logs:
            await switches.reload()

        assert switches.current == LOADED
        assert logs[0]['event'] == 'switches_reload_failed'

    def test_everything_is_on_with_no_copy(self, switches):
        assert switches.current == Switches()


class TestRun:
    @pytest.fixture
    def run_for(self, switches, mocker):
        async def _run_for(seconds: int) -> None:
            clock = mocker.patch(
                'bot.application.commands.bot_switches.monotonic', return_value=0.0
            )

            async def sleep(waited: float) -> None:
                clock.return_value += waited
                if clock.return_value > seconds:
                    raise asyncio.CancelledError

            mocker.patch('bot.application.commands.bot_switches.asyncio.sleep', sleep)
            with pytest.raises(asyncio.CancelledError):
                await switches.run()

        return _run_for

    @pytest.mark.anyio
    async def test_reads_the_table_again_every_hour(self, run_for, store):
        await run_for(2 * BotSwitches.RELOAD_SECONDS)

        assert store.load.await_count == 3

    @pytest.mark.anyio
    async def test_tries_again_in_a_minute_after_a_failure(self, run_for, switches, store):
        store.load.side_effect = [OSError(), LOADED]

        await run_for(BotSwitches.RETRY_SECONDS)

        assert switches.current == LOADED

    @pytest.mark.anyio
    async def test_a_change_that_could_not_be_read_back_takes_effect_soon(
        self, run_for, switches, store
    ):
        await switches.reload()
        store.load.side_effect = [OSError(), Switches()]
        await switches.apply(store.set_maintenance('owner', Maintenance()))

        await run_for(BotSwitches.RETRY_SECONDS)

        assert switches.current == Switches()


class TestFirstNotice:
    @pytest.mark.anyio
    async def test_a_restart_does_not_tell_the_chat_again(self, store):
        redis = FakeRedis()
        data = GroupCommandDataFactory(jid='1@g.us')

        assert await AwayNotices(redis).is_first('maintenance', data) is True
        assert await AwayNotices(redis).is_first('maintenance', data) is False
        assert await AwayNotices(redis).is_first('agent', data) is True

    @pytest.mark.anyio
    async def test_the_chat_is_told_again_hours_later(self, store):
        redis = FakeRedis()
        data = GroupCommandDataFactory(jid='1@g.us', platform='whatsapp')

        await AwayNotices(redis).is_first('maintenance', data)

        (key,) = await redis.keys()
        assert await redis.ttl(key) == AwayNotices.NOTICE_SECONDS

    @pytest.mark.anyio
    async def test_stays_quiet_when_redis_is_down(self, store, mocker):
        redis = mocker.AsyncMock()
        redis.set.side_effect = RedisError

        told = await AwayNotices(redis).is_first('maintenance', GroupCommandDataFactory())

        assert told is False

    @pytest.mark.anyio
    async def test_tells_every_time_without_redis(self):
        data = GroupCommandDataFactory()

        assert await AwayNotices().is_first('maintenance', data)
        assert await AwayNotices().is_first('maintenance', data)
