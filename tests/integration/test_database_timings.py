import pytest
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from pymongo.errors import OperationFailure
from redis.asyncio import Redis
from redis.observability import reset_observability_instance
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from bot.infrastructure.database.database import Database
from bot.infrastructure.mongo.mongodb import MongoDBConnection
from bot.infrastructure.observability import database_timings
from bot.infrastructure.observability.database_sizes import mongo_size, redis_size

pytestmark = pytest.mark.anyio


@pytest.fixture
def timings(mocker):
    reader = InMemoryMetricReader()
    provider = MeterProvider(metric_readers=[reader])
    histogram = database_timings.duration_histogram(provider.get_meter('test'))
    mocker.patch.object(database_timings, '_duration', histogram)
    mocker.patch('opentelemetry.metrics.get_meter_provider', return_value=provider)
    mocker.patch('redis.asyncio.observability.recorder._async_metrics_collector', None)

    def read() -> set[tuple[str, str, str | None]]:
        return {
            (
                point.attributes['db.system'],
                point.attributes['db.operation.name'],
                point.attributes.get('error.type'),
            )
            for resource in reader.get_metrics_data().resource_metrics
            for scope in resource.scope_metrics
            for metric in scope.metrics
            if metric.name == 'db.client.operation.duration'
            for point in metric.data.data_points
        }

    yield read
    reset_observability_instance()


async def test_postgres_tells_the_connection_from_the_statements(timings, postgres_url):
    Database.configure(postgres_url)

    async with Database.engine().connect() as connection:
        await connection.execute(text('select 1'))
        with pytest.raises(ProgrammingError):
            await connection.execute(text('select * from nowhere'))
    await Database.close()

    recorded = timings()
    assert ('postgresql', 'CONNECT', None) in recorded
    assert ('postgresql', 'SELECT', None) in recorded
    assert ('postgresql', 'SELECT', 'ProgrammingError') in recorded


async def test_mongo_names_what_failed(timings, mongo_uri):
    MongoDBConnection.configure(mongo_uri, db_name='timings_test')
    people = MongoDBConnection.collection('people')

    await people.insert_one({'name': 'Zé'})
    with pytest.raises(OperationFailure):
        await people.find_one({'$nothing': 1})
    size = await mongo_size()
    await MongoDBConnection.close()

    assert size > 0
    assert {('mongodb', 'INSERT', None), ('mongodb', 'FIND', 'BadValue')} <= timings()


async def test_redis_measures_itself(timings, redis_url):
    database_timings.time_redis()

    async with Redis.from_url(redis_url) as redis:
        await redis.set('name', 'Zé')
        size = await redis_size(redis)

    assert size > 0
    assert ('redis', 'SET', None) in timings()
