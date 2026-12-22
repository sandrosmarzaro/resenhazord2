import json
import zlib

import pytest
from fakeredis.aioredis import FakeRedis
from redis.asyncio import Redis

from bot.infrastructure.execution_store import ExecutionStore

RECORD = {'execution': {'command': 'moeda', 'outcome': 'success'}}


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def redis():
    return FakeRedis()


class TestFind:
    @pytest.mark.anyio
    async def test_finds_the_record_by_any_reply_it_produced(self, redis):
        store = ExecutionStore(redis)
        await store.save(RECORD, 'whatsapp', 'g@g.us', ['3EB0A', '3EB0B'])

        found = await store.find('whatsapp', 'g@g.us', '3EB0B')

        assert found == RECORD

    @pytest.mark.anyio
    async def test_an_unknown_reply_has_no_record(self, redis):
        store = ExecutionStore(redis)

        assert await store.find('whatsapp', 'g@g.us', '3EB0A') is None

    @pytest.mark.anyio
    async def test_the_same_message_id_in_another_chat_is_another_reply(self, redis):
        store = ExecutionStore(redis)
        await store.save(RECORD, 'whatsapp', 'g@g.us', ['3EB0A'])

        assert await store.find('whatsapp', 'other@g.us', '3EB0A') is None

    @pytest.mark.anyio
    async def test_a_reply_whose_record_expired_has_none(self, redis):
        store = ExecutionStore(redis)
        await store.save(RECORD, 'discord', '42', ['7', '8'])
        await redis.delete('execution_reply:discord:42:7')

        assert await store.find('discord', '42', '8') is None

    @pytest.mark.anyio
    async def test_finds_a_record_stored_before_it_moved_under_the_reply(self, redis):
        await redis.set('execution:5f1c', zlib.compress(json.dumps(RECORD).encode()))
        await redis.set('execution_reply:telegram:-100:1', 'execution:5f1c')

        assert await ExecutionStore(redis).find('telegram', '-100', '1') == RECORD


class TestSave:
    @pytest.mark.anyio
    async def test_every_key_expires_after_the_retention(self, redis):
        store = ExecutionStore(redis)

        await store.save(RECORD, 'telegram', '-100', ['1', '2'])

        ttls = {await redis.ttl(key) for key in await redis.keys('*')}
        assert ttls == {ExecutionStore.RETENTION_SECONDS}

    @pytest.mark.anyio
    async def test_a_command_with_one_reply_writes_one_key(self, redis):
        store = ExecutionStore(redis)

        await store.save(RECORD, 'whatsapp', 'g@g.us', ['3EB0A'])

        assert await redis.keys('*') == [b'execution_reply:whatsapp:g@g.us:3EB0A']

    @pytest.mark.anyio
    async def test_a_command_without_a_reply_stores_nothing(self, redis):
        store = ExecutionStore(redis)

        await store.save(RECORD, 'telegram', '-100', [])

        assert await redis.keys('*') == []

    @pytest.mark.anyio
    async def test_a_failed_write_does_not_raise(self):
        store = ExecutionStore(Redis.from_url('redis://127.0.0.1:1'))

        await store.save(RECORD, 'telegram', '-100', ['1'])


class TestWithoutRedis:
    @pytest.mark.anyio
    async def test_saving_is_a_no_op(self):
        await ExecutionStore(None).save(RECORD, 'telegram', '-100', ['1'])

    @pytest.mark.anyio
    async def test_nothing_is_found(self):
        assert await ExecutionStore(None).find('telegram', '-100', '1') is None
