from typing import Any, ClassVar

from pymongo.asynchronous.collection import AsyncCollection
from pymongo.errors import DuplicateKeyError

from bot.domain.models.chats.mention_list import MentionList
from bot.infrastructure.mongo.mongodb import MongoDBConnection


def _lists() -> AsyncCollection[Any]:
    return MongoDBConnection.collection('groups_mentions')


class MentionListStore:
    async def of_chat(self, chat_jid: str) -> list[MentionList]:
        document = await _lists().find_one({'_id': chat_jid})
        if document is None:
            return []
        return [
            MentionList(group['name'], group['participants'])
            for group in document.get('groups', [])
        ]

    async def create(self, chat_jid: str, new: MentionList) -> bool:
        # The name check lives in the filter: a unique index can't reach inside one document.
        query = {'_id': chat_jid, 'groups.name': {'$ne': new.name}}
        update = {'$push': {'groups': {'name': new.name, 'participants': new.members}}}
        try:
            await _lists().update_one(query, update, upsert=True)
        except DuplicateKeyError:
            # The name is taken, or another create just made the chat's document.
            result = await _lists().update_one(query, update)
            return result.modified_count == 1
        return True

    async def delete(self, chat_jid: str, name: str) -> bool:
        result = await _lists().update_one(
            {'_id': chat_jid, 'groups.name': name}, {'$pull': {'groups': {'name': name}}}
        )
        return result.modified_count > 0


class MentionListEditor:
    _NAME: ClassVar[str] = 'groups.name'

    async def rename(self, chat_jid: str, old_name: str, new_name: str) -> bool:
        # array_filters, since the positional $ is undefined next to a $ne on its array.
        names = [{self._NAME: old_name}, {self._NAME: {'$ne': new_name}}]
        result = await _lists().update_one(
            {'_id': chat_jid, '$and': names},
            {'$set': {'groups.$[target].name': new_name}},
            array_filters=[{'target.name': old_name}],
        )
        return result.modified_count > 0

    async def add(self, chat_jid: str, name: str, jids: list[str]) -> bool:
        result = await _lists().update_one(
            {'_id': chat_jid, self._NAME: name},
            {'$addToSet': {'groups.$.participants': {'$each': jids}}},
        )
        return result.matched_count > 0

    async def remove(self, chat_jid: str, name: str, jids: list[str]) -> bool:
        result = await _lists().update_one(
            {'_id': chat_jid, self._NAME: name},
            {'$pull': {'groups.$.participants': {'$in': jids}}},
        )
        return result.modified_count > 0
