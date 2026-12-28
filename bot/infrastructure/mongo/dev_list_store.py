from collections.abc import Iterable
from typing import ClassVar

from bot.domain.shared.jid import strip_jid
from bot.infrastructure.mongo.mongodb import MongoDBConnection


class DevForms:
    """Under which ids an entry may be. Its first id is the _id, and the others its aliases."""

    COLLECTION: ClassVar[str] = 'dev_list'
    JID_SUFFIXES: ClassVar[tuple[str, ...]] = ('@lid', '@s.whatsapp.net')
    NAMESPACED_PREFIXES: ClassVar[tuple[str, ...]] = ('discord:', 'telegram:')

    @classmethod
    def matching(cls, ids: Iterable[str]) -> dict:
        candidates = {'$in': cls.all(ids)}
        return {'$or': [{'_id': candidates}, {'aliases': candidates}]}

    @classmethod
    def all(cls, ids: Iterable[str]) -> list[str]:
        return [form for one in ids for form in cls._of(one)]

    @classmethod
    def _of(cls, one: str) -> list[str]:
        # A namespaced key (discord:<id>) only matches itself, never a WhatsApp suffix.
        if one.startswith(cls.NAMESPACED_PREFIXES):
            return [one]
        number = strip_jid(one)
        return [f'{number}{suffix}' for suffix in cls.JID_SUFFIXES]


class MongoDevCheck:
    async def is_dev(self, *ids: str) -> bool:
        """Whether any of a person's ids is a dev's."""
        devs = MongoDBConnection.collection(DevForms.COLLECTION)
        return await devs.find_one(DevForms.matching(ids)) is not None


class MongoDevList:
    async def add(self, jids: list[str]) -> bool:
        devs = MongoDBConnection.collection(DevForms.COLLECTION)
        key, *aliases = jids
        result = await devs.update_one(
            {'_id': key}, {'$addToSet': {'aliases': {'$each': aliases}}}, upsert=True
        )
        # An entry stored under another form would outlive the dev's removal.
        await devs.delete_many({'_id': {'$in': DevForms.all(jids), '$ne': key}})
        return result.upserted_id is not None

    async def remove(self, jids: list[str]) -> bool:
        devs = MongoDBConnection.collection(DevForms.COLLECTION)
        result = await devs.delete_many(DevForms.matching(jids))
        return result.deleted_count > 0

    async def list_all(self) -> list[str]:
        devs = MongoDBConnection.collection(DevForms.COLLECTION)
        return [entry['_id'] async for entry in devs.find()]
