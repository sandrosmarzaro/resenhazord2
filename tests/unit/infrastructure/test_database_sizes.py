import asyncio

import pytest
from redis.exceptions import RedisError
from structlog.testing import capture_logs
from upstash_vector import AsyncIndex

from bot.composition.usage import size_readers
from bot.infrastructure.observability import database_sizes
from bot.infrastructure.observability.database_sizes import (
    measure_hourly,
    mongo_size,
    redis_size,
    vector_size,
)
from bot.settings import Settings

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return 'asyncio'


async def _one_round(readers, mocker) -> None:
    mocker.patch.object(database_sizes.asyncio, 'sleep', side_effect=asyncio.CancelledError)
    with pytest.raises(asyncio.CancelledError):
        await measure_hourly(readers)


async def test_one_that_fails_does_not_hold_the_others(mocker):
    size = mocker.patch.object(database_sizes, '_size')
    readers = {
        'redis': mocker.AsyncMock(side_effect=RedisError),
        'mongodb': mocker.AsyncMock(return_value=2_386_422),
    }

    with capture_logs() as logs:
        await _one_round(readers, mocker)

    size.set.assert_called_once_with(2_386_422, {'db.system': 'mongodb'})
    assert [(log['event'], log['system'], log['error']) for log in logs] == [
        ('database_size_failed', 'redis', 'RedisError')
    ]


async def test_mongo_counts_the_documents_and_the_indexes(mocker, mock_mongodb_collection):
    collection = mock_mongodb_collection('groups_mentions')
    collection.database.command = mocker.AsyncMock(
        return_value={'dataSize': 400.0, 'indexSize': 90.0, 'storageSize': 7.0}
    )

    assert await mongo_size() == 490


async def test_redis_counts_the_memory_in_use(mocker):
    redis = mocker.Mock(info=mocker.AsyncMock(return_value={'used_memory': 2_880_000}))

    assert await redis_size(redis) == 2_880_000


async def test_the_vector_index_tells_its_own_size(respx_mock):
    respx_mock.route(url='https://vector.example/info').respond(
        json={
            'result': {
                'vectorCount': 277,
                'pendingVectorCount': 0,
                'indexSize': 1_500_000,
                'dimension': 1024,
                'similarityFunction': 'COSINE',
                'namespaces': {},
            }
        }
    )

    assert await vector_size(AsyncIndex(url='https://vector.example', token='-')) == 1_500_000


def test_measures_only_what_is_configured():
    bare = Settings.model_construct()
    full = Settings.model_construct(
        redis_url='redis://localhost', upstash_vector_rest_url='https://vector.example'
    )

    assert set(size_readers(bare)) == {'mongodb'}
    assert set(size_readers(full)) == {'mongodb', 'redis', 'upstash_vector'}
