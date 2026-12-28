import asyncio
from datetime import UTC, datetime

import pytest
from fakeredis import FakeServer
from fakeredis.aioredis import FakeRedis
from structlog.testing import capture_logs

from bot.application.chats.people import People
from bot.application.usage.moment_log import MomentLog
from bot.application.usage.origins import Origins
from bot.domain.models.command.config import CommandConfig, CommandScope
from bot.domain.models.usage.moment import Moment, Origin
from bot.infrastructure.usage.moment_store import SqlMomentStore
from bot.infrastructure.usage.pending_tally import PendingTally
from tests.factories.command_data import GroupCommandDataFactory, PrivateCommandDataFactory

D20 = CommandConfig(name='d20')
THREE = datetime(2026, 12, 27, 15, tzinfo=UTC)
ARGENTINA = Origin('AR', 'America/Buenos_Aires')


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture(autouse=True)
def clock(mocker):
    clock = mocker.patch('bot.application.usage.moment_log.datetime', wraps=datetime)
    clock.now.return_value = THREE.replace(minute=42, second=7)
    return clock


@pytest.fixture
def redis_server():
    return FakeServer()


@pytest.fixture
def store(mocker):
    return mocker.create_autospec(SqlMomentStore, instance=True)


@pytest.fixture
def log(redis_server, store):
    redis = FakeRedis(server=redis_server)
    return MomentLog(redis, PendingTally(redis, 'moments'), store, Origins(People()))


def message(message_id='one', **fields):
    values = {'platform': 'telegram', 'message_id': message_id, **fields}
    return GroupCommandDataFactory(**{'jid': '1', **values})


async def settle(log):
    await asyncio.gather(*log._counting)


async def saved(log, store):
    await settle(log)
    await log.copy()
    return [moment for call in store.save.await_args_list for moment in call.args[0]]


class TestRecord:
    @pytest.mark.anyio
    async def test_adds_up_the_hour(self, log, store):
        log.record(D20, message('one'), None)
        log.record(D20, message('two'), None)
        log.record(D20, message('three'), ValueError())

        assert await saved(log, store) == [
            Moment(THREE, 'telegram', 'd20', Origin(), runs=3, failures=1)
        ]

    @pytest.mark.anyio
    async def test_keeps_the_places_apart_and_counts_private_chats(self, log, store):
        private = PrivateCommandDataFactory(platform='web', message_id=None, origin=ARGENTINA)
        for _ in range(2):
            log.record(D20, private, None)
        log.record(D20, message(), None)

        assert {(one.platform, one.origin, one.runs) for one in await saved(log, store)} == {
            ('web', ARGENTINA, 2),
            ('telegram', Origin(), 1),
        }

    @pytest.mark.anyio
    async def test_counts_a_redelivered_message_once(self, log, store):
        for _ in range(2):
            log.record(D20, message(), None)
            await settle(log)

        [moment] = await saved(log, store)

        assert moment.runs == 1

    @pytest.mark.anyio
    async def test_whatsapp_is_the_platform_of_who_says_none(self, log, store):
        log.record(D20, message(platform=None), None)

        [moment] = await saved(log, store)

        assert moment.platform == 'whatsapp'

    @pytest.mark.anyio
    async def test_leaves_out_the_commands_of_devs(self, log, store):
        log.record(CommandConfig(name='dev', scope=CommandScope.DEV), message(), None)

        assert await saved(log, store) == []

    @pytest.mark.anyio
    async def test_a_redis_outage_only_loses_the_count(self, log, redis_server):
        redis_server.connected = False

        with capture_logs() as logs:
            log.record(D20, message(), None)
            await settle(log)

        assert [entry['event'] for entry in logs] == ['moment_not_counted']
