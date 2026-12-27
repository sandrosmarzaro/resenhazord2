import asyncio
from collections.abc import Awaitable, Callable

import structlog
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

logger = structlog.get_logger()

COPY_SECONDS = 3600


async def copy_hourly(*copies: Callable[[], Awaitable[None]]) -> None:
    """Take the counts from Redis to Postgres. One that fails doesn't hold the others."""
    while True:
        for copy in copies:
            try:
                await copy()
            except (SQLAlchemyError, RedisError, OSError) as error:
                logger.warning('usage_copy_failed', error=type(error).__name__)
        await asyncio.sleep(COPY_SECONDS)
