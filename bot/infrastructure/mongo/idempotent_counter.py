from typing import Any, cast

from pymongo.errors import DuplicateKeyError

from bot.infrastructure.mongo.mongodb import MongoDBConnection


class IdempotentCounter:
    """A Mongo counter that counts each key once, so an at-least-once redelivery
    (ADR 0001) doesn't bump it twice."""

    DOCUMENT_ID = 'counter'
    RECENT_FIELD = 'recent_keys'
    # Redelivery comes within minutes, so only the latest keys need remembering.
    RECENT_LIMIT = 50

    def __init__(self, collection: str, field: str) -> None:
        self._collection = collection
        self._field = field

    async def increment(self, key: str | None) -> int:
        if key is None:
            return await self._increment({'_id': self.DOCUMENT_ID})
        try:
            return await self._count_once(key)
        except DuplicateKeyError:
            # The filter missed, so the upsert tried a second document with the same _id.
            # Another key may have just created the first one, and then this one still counts.
            return await self._count_again(key)

    async def _count_again(self, key: str) -> int:
        try:
            return await self._count_once(key)
        except DuplicateKeyError:
            # The key was already counted. A zero step reads the current count.
            return await self._increment({'_id': self.DOCUMENT_ID}, step=0)

    async def _count_once(self, key: str) -> int:
        return await self._increment(
            {'_id': self.DOCUMENT_ID, self.RECENT_FIELD: {'$ne': key}},
            {'$push': {self.RECENT_FIELD: {'$each': [key], '$slice': -self.RECENT_LIMIT}}},
        )

    async def _increment(self, query: dict, extra_update: dict | None = None, step: int = 1) -> int:
        document = await MongoDBConnection.collection(self._collection).find_one_and_update(
            query,
            {'$inc': {self._field: step}, **(extra_update or {})},
            return_document=True,
            upsert=True,
        )
        # An upsert that returns the updated document never returns None.
        return cast('dict[str, Any]', document)[self._field]
