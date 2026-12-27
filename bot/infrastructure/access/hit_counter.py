from redis.asyncio import Redis


async def count_hit(redis: Redis, key: str, window_seconds: int) -> int:
    async with redis.pipeline(transaction=True) as pipeline:
        # SET NX opens the window with its TTL; INCR keeps that TTL.
        pipeline.set(key, 0, ex=window_seconds, nx=True)
        pipeline.incr(key)
        _, hits = await pipeline.execute()
    return hits
