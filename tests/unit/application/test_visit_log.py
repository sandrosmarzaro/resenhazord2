import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from fakeredis import FakeServer
from fakeredis.aioredis import FakeRedis
from structlog.testing import capture_logs

from bot.application.usage.visit_log import VisitLog
from bot.domain.models.usage.moment import Visit, VisitOutcome
from bot.infrastructure.usage.pending_tally import PendingTally
from bot.infrastructure.usage.visit_store import SqlVisitStore

NOW = datetime(2026, 12, 27, 15, 42, tzinfo=UTC)
THREE = NOW.replace(minute=0)


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture(autouse=True)
def clock(mocker):
    clock = mocker.patch('bot.application.usage.visit_log.datetime', wraps=datetime)
    clock.now.return_value = NOW
    return clock


@pytest.fixture
def redis_server():
    return FakeServer()


@pytest.fixture
def store(mocker):
    return mocker.create_autospec(SqlVisitStore, instance=True)


@pytest.fixture
def log(redis_server, store):
    return VisitLog(PendingTally(FakeRedis(server=redis_server), 'visits'), store)


@pytest.mark.anyio
async def test_adds_up_what_each_visitor_asked(log, store):
    for address in ('2001:db8::1', '2001:db8::2'):
        log.record(address, 'd20', VisitOutcome.REPLY)
    log.record('203.0.113.9', '', VisitOutcome.REFUSED)
    await asyncio.gather(*log._writing)

    await log.copy()

    [call] = store.save.await_args_list
    assert sorted(call.args[0], key=lambda visit: visit.count) == [
        Visit(THREE, '203.0.113.9', '', VisitOutcome.REFUSED, 1),
        Visit(THREE, '2001:db8::/64', 'd20', VisitOutcome.REPLY, 2),
    ]


@pytest.mark.anyio
async def test_forgets_after_ninety_days_even_when_nothing_can_be_saved(log, store):
    store.save.side_effect = OSError('down')
    log.record('203.0.113.9', 'd20', VisitOutcome.REPLY)
    await asyncio.gather(*log._writing)

    with pytest.raises(OSError, match='down'):
        await log.copy()

    store.forget.assert_awaited_once_with(before=NOW - timedelta(days=90))


@pytest.mark.anyio
async def test_a_redis_outage_only_loses_the_count(log, redis_server):
    redis_server.connected = False

    with capture_logs() as logs:
        log.record('203.0.113.9', 'd20', VisitOutcome.REPLY)
        await asyncio.gather(*log._writing)

    assert [entry['event'] for entry in logs] == ['visit_not_counted']
