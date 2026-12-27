import pytest

from bot.domain.models.chats.mention_list import MentionList
from bot.infrastructure.mongo.mention_list_store import (
    MentionListEditor,
    MentionListStore,
    MentionNicknameStore,
)
from bot.infrastructure.mongo.mongodb import MongoDBConnection

CHAT = '120363044041082732@g.us'
LISTS = MentionListStore()
NICKNAMES = MentionNicknameStore()


@pytest.fixture(autouse=True)
async def two_lists(mongo_uri):
    MongoDBConnection.reset()
    MongoDBConnection.configure(mongo_uri, db_name='mention_nicknames_test')
    collection = MongoDBConnection.collection('groups_mentions')
    # As the lists saved before nicknames existed.
    groups = [{'name': name, 'participants': ['1@lid']} for name in ('lol', 'cs')]
    await collection.delete_many({})
    await collection.insert_one({'_id': CHAT, 'groups': groups})
    yield
    await MongoDBConnection.close()


@pytest.mark.anyio
class TestMentionNicknameStore:
    async def test_only_the_named_list_gets_it(self):
        added = await NICKNAMES.add(CHAT, 'cs', 'counter')

        assert added
        assert await LISTS.of_chat(CHAT) == [
            MentionList('lol', ['1@lid']),
            MentionList('cs', ['1@lid'], ['counter']),
        ]

    async def test_a_name_belongs_to_one_list(self):
        await NICKNAMES.add(CHAT, 'lol', 'league')

        assert not await NICKNAMES.add(CHAT, 'cs', 'league')
        assert not await NICKNAMES.add(CHAT, 'cs', 'lol')
        assert not await NICKNAMES.add(CHAT, 'dota', 'dotinha')
        assert not await LISTS.create(CHAT, MentionList('league', []))
        assert not await MentionListEditor().rename(CHAT, 'cs', 'league')

    async def test_a_removed_one_is_free_again(self):
        await NICKNAMES.add(CHAT, 'lol', 'league')

        assert not await NICKNAMES.remove(CHAT, 'cs', 'league')
        assert await NICKNAMES.remove(CHAT, 'lol', 'league')
        assert not await NICKNAMES.remove(CHAT, 'lol', 'league')
        assert await NICKNAMES.add(CHAT, 'cs', 'league')
