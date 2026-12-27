"""Dev list service — manages developer JIDs in MongoDB."""

from bot.domain.shared.jid import strip_jid
from bot.infrastructure.mongo.mongodb import MongoDBConnection


class MongoDevList:
    # One entry per dev: the first JID is the _id, the others are its aliases. One form
    # is enough to recognize a dev, and also to revoke every other.
    COLLECTION = 'dev_list'
    JID_SUFFIXES = ('@lid', '@s.whatsapp.net')
    NAMESPACED_PREFIXES = ('discord:', 'telegram:')

    async def is_dev(self, jid: str) -> bool:
        col = MongoDBConnection.collection(self.COLLECTION)
        return await col.find_one(self._matching([jid])) is not None

    async def add(self, jids: list[str]) -> bool:
        col = MongoDBConnection.collection(self.COLLECTION)
        key, *aliases = jids
        result = await col.update_one(
            {'_id': key}, {'$addToSet': {'aliases': {'$each': aliases}}}, upsert=True
        )
        # An entry stored under another form would outlive the dev's removal.
        await col.delete_many({'_id': {'$in': self._candidates(jids), '$ne': key}})
        return result.upserted_id is not None

    async def remove(self, jids: list[str]) -> bool:
        col = MongoDBConnection.collection(self.COLLECTION)
        result = await col.delete_many(self._matching(jids))
        return result.deleted_count > 0

    async def list_all(self) -> list[str]:
        col = MongoDBConnection.collection(self.COLLECTION)
        return [doc['_id'] async for doc in col.find()]

    def _matching(self, jids: list[str]) -> dict:
        candidates = {'$in': self._candidates(jids)}
        return {'$or': [{'_id': candidates}, {'aliases': candidates}]}

    def _candidates(self, jids: list[str]) -> list[str]:
        return [candidate for jid in jids for candidate in self._forms(jid)]

    def _forms(self, jid: str) -> list[str]:
        # A namespaced key (discord:<id>) only matches itself, never a WhatsApp suffix.
        if jid.startswith(self.NAMESPACED_PREFIXES):
            return [jid]
        number = strip_jid(jid)
        return [f'{number}{suffix}' for suffix in self.JID_SUFFIXES]
