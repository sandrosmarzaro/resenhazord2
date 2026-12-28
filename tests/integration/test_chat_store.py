from datetime import date

import pytest
from sqlalchemy import text

from bot.domain.models.chats.chat_config import ChatKey, ChatPolicy, ChatType
from bot.domain.models.command.config import Platform
from bot.domain.models.people.audit_entry import Change
from bot.domain.models.usage.usage import Usage
from bot.infrastructure.database.audit_store import SqlAuditStore
from bot.infrastructure.database.chat_store import SqlChatLookup, SqlChatStore
from bot.infrastructure.database.config_store import SqlConfigStore
from bot.infrastructure.database.database import Database
from bot.infrastructure.database.models import Base
from bot.infrastructure.usage.usage_store import SqlUsageStore

ONE = ChatKey('whatsapp', '1@g.us', ChatType.GROUP)
MONDAY = date(2026, 12, 21)
TUESDAY = date(2026, 12, 22)


@pytest.fixture
async def store(postgres_url):
    Database.configure(postgres_url)
    async with Database.engine().begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.execute(text('TRUNCATE chat, audit_entry CASCADE'))
    yield SqlChatStore()
    await Database.close()


async def named(store, name):
    [chat] = [use.chat for use in await SqlChatLookup().ranked(MONDAY) if use.chat.name == name]
    return chat


class TestReplace:
    @pytest.mark.anyio
    async def test_keeps_what_the_platform_lists_and_no_other_platform_changes(self, store):
        await store.replace(Platform.TELEGRAM, {'-1': 'Bola'})
        await store.replace(Platform.WHATSAPP, {'1@g.us': 'Resenha', '2@g.us': 'Trabalho'})

        await store.replace(Platform.WHATSAPP, {'1@g.us': 'Resenha 2', '3@g.us': 'Novo'})

        assert await store.names('whatsapp') == {'1@g.us': 'Resenha 2', '3@g.us': 'Novo'}
        assert await store.names('telegram') == {'-1': 'Bola'}

    @pytest.mark.anyio
    async def test_a_group_the_bot_comes_back_to_keeps_its_configuration(self, store):
        await SqlConfigStore().apply(ONE, ChatPolicy.CURATED)
        await store.replace(Platform.WHATSAPP, {'2@g.us': 'Outro'})
        assert '1@g.us' not in await store.names('whatsapp')

        await store.replace(Platform.WHATSAPP, {'1@g.us': 'Resenha'})

        assert await store.names('whatsapp') == {'1@g.us': 'Resenha'}
        assert (await SqlConfigStore().load('whatsapp', '1@g.us')).policy is ChatPolicy.CURATED

    @pytest.mark.anyio
    async def test_takes_an_empty_list(self, store):
        await store.replace(Platform.TELEGRAM, {'-1': 'Bola'})

        await store.replace(Platform.TELEGRAM, {})

        assert await store.names('telegram') == {}


class TestNames:
    @pytest.mark.anyio
    async def test_no_private_chat_and_no_name_yet(self, store):
        await SqlConfigStore().apply(ONE, ChatPolicy.OPEN)
        private = ChatKey('whatsapp', '55@lid', ChatType.PRIVATE)
        await SqlConfigStore().apply(private, ChatPolicy.OPEN)

        assert await store.names('whatsapp') == {'1@g.us': ''}


class TestRanked:
    @pytest.mark.anyio
    async def test_the_most_used_first_with_the_last_day(self, store):
        names = {'1@g.us': 'Resenha', '2@g.us': 'Zebra', '3@g.us': 'abelha'}
        await store.replace(Platform.WHATSAPP, names)
        await SqlUsageStore().save(TUESDAY, [Usage(ONE, 'd20', 2), Usage(ONE, 'oi', 1)])
        # A copy that was late doesn't take the date back.
        await SqlUsageStore().save(MONDAY, [Usage(ONE, 'd20', 5)])

        ranked = await SqlChatLookup().ranked(TUESDAY)

        assert [(use.chat.name, use.uses, use.chat.last_seen_on) for use in ranked] == [
            ('Resenha', 3, TUESDAY),
            ('abelha', 0, None),
            ('Zebra', 0, None),
        ]


class TestLeave:
    @pytest.mark.anyio
    async def test_takes_it_off_the_list_and_records_who_did(self, store):
        await store.replace(Platform.WHATSAPP, {'1@g.us': 'Resenha', '2@g.us': 'Outro'})
        chat = await named(store, 'Resenha')
        assert await SqlChatLookup().find(chat.id) == chat

        await store.leave('owner', chat)

        assert await SqlChatLookup().find(chat.id) is None
        assert await store.names('whatsapp') == {'2@g.us': 'Outro'}
        [entry] = await SqlAuditStore().latest()
        before = {'native_id': '1@g.us', 'name': 'Resenha'}
        assert entry.change == Change('owner', 'chat.leave', 'whatsapp', before, None)
