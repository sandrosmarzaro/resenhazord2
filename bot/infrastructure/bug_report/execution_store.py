import json
import zlib
from typing import Any, ClassVar

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

from bot.data.telemetry.execution_dictionary import EXECUTION_DICTIONARY

logger = structlog.get_logger()


class ExecutionStore:
    """Execution records in Redis, found again by any reply message they produced.

    The compressed record lives under the command's first reply, and each further reply
    points to that key, all expiring together.
    Every command writes one, so the retention is short: the Redis plan is 30 MB and
    shared with the agent checkpointer and the inboxes.
    """

    RETENTION_SECONDS: ClassVar[int] = 3 * 86_400
    _REPLY_PREFIX: ClassVar[str] = 'execution_reply'
    # A key to follow, and never how a zlib stream starts. It also matches the
    # execution:<uuid> keys that held every record before it moved under the reply.
    _POINTER_PREFIX: ClassVar[bytes] = b'execution'

    def __init__(self, redis: Redis | None) -> None:
        self._redis = redis

    async def save(
        self, record: dict[str, Any], platform: str, chat: str, message_ids: list[str]
    ) -> None:
        if self._redis is None or not message_ids:
            return
        record_key, *pointers = [
            self._reply_key(platform, chat, message_id) for message_id in message_ids
        ]
        try:
            async with self._redis.pipeline(transaction=False) as pipeline:
                pipeline.set(record_key, self._encode(record), ex=self.RETENTION_SECONDS)
                for pointer in pointers:
                    pipeline.set(pointer, record_key, ex=self.RETENTION_SECONDS)
                await pipeline.execute()
        except RedisError as error:
            # The reply is already out; a missing record only costs a later ,bug.
            logger.warning('execution_record_failed', error=str(error))

    async def find(self, platform: str, chat: str, message_id: str) -> dict[str, Any] | None:
        if self._redis is None:
            return None
        encoded = await self._redis.get(self._reply_key(platform, chat, message_id))
        if encoded is not None and encoded.startswith(self._POINTER_PREFIX):
            encoded = await self._redis.get(encoded)
        return None if encoded is None else self._decode(encoded)

    @classmethod
    def _reply_key(cls, platform: str, chat: str, message_id: str) -> str:
        # WhatsApp message ids are only unique within a chat.
        return f'{cls._REPLY_PREFIX}:{platform}:{chat}:{message_id}'

    @staticmethod
    def _encode(record: dict[str, Any]) -> bytes:
        text = json.dumps(record, default=str, separators=(',', ':'))
        stream = zlib.compressobj(zdict=EXECUTION_DICTIONARY)
        return stream.compress(text.encode()) + stream.flush()

    @staticmethod
    def _decode(encoded: bytes) -> dict[str, Any]:
        # A stream says whether it needs the dictionary, so a plain one reads too.
        return json.loads(zlib.decompressobj(zdict=EXECUTION_DICTIONARY).decompress(encoded))
