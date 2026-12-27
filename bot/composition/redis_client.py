from redis.asyncio import Redis

from bot.settings import Settings


def redis_client(settings: Settings) -> Redis | None:
    return Redis.from_url(settings.redis_url) if settings.redis_url else None
