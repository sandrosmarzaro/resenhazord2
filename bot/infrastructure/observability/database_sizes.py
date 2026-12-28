"""How full each database is, to see a free plan's limit before the bot hits it.

Neon isn't here: Grafana asks it for the size, only while somebody looks at the dashboard.
"""

import asyncio
from collections.abc import Awaitable, Callable, Mapping

import httpx
import structlog
from opentelemetry import metrics
from pymongo.errors import PyMongoError
from redis.asyncio import Redis
from redis.exceptions import RedisError
from upstash_vector import AsyncIndex
from upstash_vector.errors import UpstashError

from bot.infrastructure.mongo.mongodb import MongoDBConnection

logger = structlog.get_logger()

type SizeReader = Callable[[], Awaitable[int]]

MEASURE_SECONDS = 3600

_size = metrics.get_meter(__name__).create_gauge(
    'database.size', unit='By', description='Bytes a database holds, as its plan counts them'
)


async def measure_hourly(readers: Mapping[str, SizeReader]) -> None:
    while True:
        for system, read in readers.items():
            try:
                _size.set(await read(), {'db.system': system})
            except (PyMongoError, RedisError, UpstashError, httpx.HTTPError, OSError) as error:
                logger.warning('database_size_failed', system=system, error=type(error).__name__)
        await asyncio.sleep(MEASURE_SECONDS)


async def mongo_size() -> int:
    database = MongoDBConnection.collection('groups_mentions').database
    stats = await database.command('dbStats')
    # Atlas counts the documents uncompressed, plus the indexes.
    return int(stats['dataSize'] + stats['indexSize'])


async def redis_size(redis: Redis) -> int:
    return (await redis.info('memory'))['used_memory']


async def vector_size(index: AsyncIndex) -> int:
    return (await index.info()).index_size
