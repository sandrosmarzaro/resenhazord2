from typing import ClassVar

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import Platform

logger = structlog.get_logger()


class AwayNotices:
    """Tells a chat once in a while that the bot is away, so another bot can't loop with it."""

    NOTICE_SECONDS: ClassVar[int] = 6 * 3600

    def __init__(self, redis: Redis | None = None) -> None:
        self._redis = redis

    async def is_first(self, notice: str, data: CommandData) -> bool:
        """Whether this chat hasn't been told yet, which counts as telling it."""
        if self._redis is None:
            return True
        key = f'notice:{notice}:{data.platform or Platform.WHATSAPP}:{data.jid}'
        try:
            return bool(await self._redis.set(key, 1, nx=True, ex=self.NOTICE_SECONDS))
        except RedisError as error:
            logger.warning('notice_not_sent', error=type(error).__name__)
            return False
