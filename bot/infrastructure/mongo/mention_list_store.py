from typing import Any

from pymongo.asynchronous.collection import AsyncCollection
from pymongo.errors import DuplicateKeyError

from bot.domain.models.chats.mention_list import MentionList
from bot.infrastructure.mongo.mongodb import MongoDBConnection


def _lists() -> AsyncCollection[Any]:
    return MongoDBConnection.collection('groups_mentions')


def _named(name: str) -> dict[str, Any]:
    return {'groups.name': name}


def _pull(path: str, what: object) -> dict[str, Any]:
    return {'$pull': {path: what}}


def _free(name: str) -> dict[str, Any]:
    return {'groups.name': {'$ne': name}, 'groups.nicknames': {'$ne': name}}


class MentionListStore:
    async def of_chat(self, chat_jid: str) -> list[MentionList]:
        document = await _lists().find_one({'_id': chat_jid})
        if document is None:
            return []
        return [
            MentionList(group['name'], group['participants'], group.get('nicknames', []))
            for group in document.get('groups', [])
        ]

    async def create(self, chat_jid: str, new: MentionList) -> bool:
        # The name check lives in the filter: a unique index can't reach inside one document.
        query = {'_id': chat_jid, **_free(new.name)}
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
            {'_id': chat_jid, **_named(name)}, _pull('groups', {'name': name})
        )
        return result.modified_count > 0


class MentionListEditor:
    async def rename(self, chat_jid: str, old_name: str, new_name: str) -> bool:
        # array_filters, since the positional $ is undefined next to a $ne on its array.
        names = [_named(old_name), _free(new_name)]
        result = await _lists().update_one(
            {'_id': chat_jid, '$and': names},
            {'$set': {'groups.$[target].name': new_name}},
            array_filters=[{'target.name': old_name}],
        )
        return result.modified_count > 0

    async def add(self, chat_jid: str, name: str, jids: list[str]) -> bool:
        result = await _lists().update_one(
            {'_id': chat_jid, **_named(name)},
            {'$addToSet': {'groups.$.participants': {'$each': jids}}},
        )
        return result.matched_count > 0

    async def remove(self, chat_jid: str, name: str, jids: list[str]) -> bool:
        result = await _lists().update_one(
            {'_id': chat_jid, **_named(name)},
            _pull('groups.$.participants', {'$in': jids}),
        )
        return result.modified_count > 0


class MentionNicknameStore:
    async def add(self, chat_jid: str, name: str, nickname: str) -> bool:
        result = await _lists().update_one(
            {'_id': chat_jid, '$and': [_named(name), _free(nickname)]},
            {'$push': {'groups.$[target].nicknames': nickname}},
            array_filters=[{'target.name': name}],
        )
        return result.modified_count > 0

    async def remove(self, chat_jid: str, name: str, nickname: str) -> bool:
        result = await _lists().update_one(
            {'_id': chat_jid, 'groups': {'$elemMatch': {'name': name, 'nicknames': nickname}}},
            _pull('groups.$.nicknames', nickname),
        )
        return result.modified_count > 0
