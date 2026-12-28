from typing import Any

from pymongo import AsyncMongoClient
from pymongo.asynchronous.collection import AsyncCollection

from bot.infrastructure.observability.database_timings import MongoTimings


class MongoDBConnection:
    _client: AsyncMongoClient[Any] | None = None
    _uri: str = ''
    _db_name: str = 'resenhazord2'

    @classmethod
    def configure(cls, uri: str, db_name: str = 'resenhazord2') -> None:
        cls._client = None
        cls._uri = uri
        cls._db_name = db_name

    @classmethod
    def collection(cls, name: str) -> AsyncCollection[Any]:
        if cls._client is None:
            cls._client = AsyncMongoClient(cls._uri, event_listeners=[MongoTimings()])
        return cls._client[cls._db_name][name]

    @classmethod
    async def close(cls) -> None:
        if cls._client:
            await cls._client.close()
            cls._client = None
