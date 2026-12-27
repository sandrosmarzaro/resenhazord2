import asyncio

import pytest
from fakeredis import FakeAsyncRedis
from redis.exceptions import ConnectionError as RedisConnectionError
from structlog.testing import capture_logs

from bot.application.usage import health_log
from bot.application.usage.health_log import HealthLog
from bot.domain.exceptions import ExternalServiceError
from bot.domain.models.usage.command_health import CommandHealth

HOUR = 3600
NOW = 1_000_000 * HOUR


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def clock(mocker):
    return mocker.patch.object(health_log.time, 'time', return_value=NOW)


@pytest.fixture
def redis():
    return FakeAsyncRedis()


@pytest.fixture
def log(redis, clock):
    return HealthLog(redis)


def caused_by(cause: Exception) -> ExternalServiceError:
    error = ExternalServiceError('fora do ar')
    error.__cause__ = cause
    return error


async def record(log, *runs):
    for command, failure in runs:
        log.record(command, failure)
    await asyncio.gather(*log._writing)


class TestOfLast:
    @pytest.mark.anyio
    async def test_the_command_that_broke_the_most_comes_first(self, log):
        slow = caused_by(TimeoutError())
        await record(
            log,
            *[('d20', None)] * 3,
            *[('short', slow)] * 2,
            ('short', KeyError('video')),
            ('short', None),
            ('dl', ExternalServiceError('fora do ar')),
        )

        assert await log.of_last(1) == [
            CommandHealth('short', runs=4, failures=3, common_error='TimeoutError'),
            CommandHealth('dl', runs=1, failures=1, common_error='ExternalServiceError'),
            CommandHealth('d20', runs=3, failures=0, common_error=None),
        ]

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('days', 'hours_ago', 'seen'), [(1, 23, True), (1, 24, False), (7, 24, True)]
    )
    async def test_counts_only_the_days_asked(self, log, clock, days, hours_ago, seen):
        await record(log, ('d20', None))
        clock.return_value = NOW + hours_ago * HOUR

        assert bool(await log.of_last(days)) is seen

    @pytest.mark.anyio
    async def test_adds_up_the_hours_of_the_period(self, log, clock):
        for hour, failure in (
            (0, OSError()),
            (1, TimeoutError()),
            (20, TimeoutError()),
            (24, None),
        ):
            clock.return_value = NOW + hour * HOUR
            await record(log, ('dl', failure))

        assert await log.of_last(1) == [
            CommandHealth('dl', runs=3, failures=2, common_error='TimeoutError')
        ]


class TestRecord:
    @pytest.mark.anyio
    async def test_the_counts_expire_after_the_longest_period(self, log, redis):
        await record(log, ('d20', None))

        [key] = await redis.keys()
        assert await redis.ttl(key) == HealthLog.KEPT_SECONDS

    @pytest.mark.anyio
    async def test_a_redis_outage_only_loses_the_count(self, log, redis, mocker):
        mocker.patch.object(redis, 'pipeline', side_effect=RedisConnectionError)

        with capture_logs() as logs:
            await record(log, ('d20', None))

        assert [(entry['event'], entry['error']) for entry in logs] == [
            ('health_not_counted', 'ConnectionError')
        ]
