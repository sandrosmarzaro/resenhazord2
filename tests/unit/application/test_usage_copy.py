import asyncio

import pytest
from redis.exceptions import RedisError
from structlog.testing import capture_logs

from bot.application.usage import usage_copy
from bot.application.usage.usage_copy import COPY_SECONDS, copy_hourly


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.mark.anyio
@pytest.mark.parametrize('failure', [OSError('down'), RedisError('down')])
async def test_one_that_fails_waits_an_hour_and_holds_no_other(mocker, failure):
    broken = mocker.AsyncMock(side_effect=[failure, None])
    other = mocker.AsyncMock()
    second_round = asyncio.Event()
    waits: list[float] = []

    async def pause(seconds: float) -> None:
        waits.append(seconds)
        if len(waits) > 1:
            second_round.set()
            await asyncio.Event().wait()

    mocker.patch.object(usage_copy.asyncio, 'sleep', pause)
    with capture_logs() as logs:
        loop = asyncio.create_task(copy_hourly(broken, other))
        async with asyncio.timeout(5):
            await second_round.wait()
        loop.cancel()

    assert [log['event'] for log in logs] == ['usage_copy_failed']
    assert waits == [COPY_SECONDS] * 2
    assert (broken.await_count, other.await_count) == (2, 2)
