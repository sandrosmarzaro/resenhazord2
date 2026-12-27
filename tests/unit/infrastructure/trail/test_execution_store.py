import base64
import json
import zlib

import pytest
from fakeredis.aioredis import FakeRedis
from redis.asyncio import Redis

from bot.domain.models.command.config import Platform
from bot.infrastructure.bug_report.command_trail import CommandTrail
from bot.infrastructure.bug_report.execution_store import ExecutionStore
from tests.factories.command_data import GroupCommandDataFactory

RECORD = {'execution': {'command': 'moeda', 'outcome': 'success'}}
# RECORD as the store writes it. It stops reading when the dictionary's text changes,
# and so would every record already in Redis.
GOLDEN = base64.b64decode('eLs68JVpq8aV43PzU1MSsTq7thYA/OESzQ==')
RUN = {
    'command': 'd20',
    'text': ',d20',
    'flags': [],
    'options': {},
    'args': '',
    'started_at': '2026-12-22T14:58:55.077232+00:00',
    'finished_at': '2026-12-22T14:58:55.077659+00:00',
    'duration_ms': 0,
    'outcome': 'success',
    'trace_id': 'a1226dbf7ca0efbd9a061441055f7c46',
    'failure': None,
}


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

    @pytest.mark.anyio
    async def test_finds_a_record_written_with_the_dictionary_in_production(self, redis):
        await redis.set('execution_reply:discord:42:7', GOLDEN)

        assert await ExecutionStore(redis).find('discord', '42', '7') == RECORD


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
    async def test_a_trail_takes_a_third_less_than_plain_compression(self, redis):
        store = ExecutionStore(redis)
        data = GroupCommandDataFactory(text=',d20', platform=Platform.WHATSAPP)
        async with CommandTrail.open(data, store) as trail:
            trail.execution = RUN
            trail.remember('3EB0A', 'Aqui está sua rolada: 18 🎲')

        stored = await redis.strlen(f'execution_reply:whatsapp:{data.jid}:3EB0A')
        record = await store.find('whatsapp', data.jid, '3EB0A')
        plain = len(zlib.compress(json.dumps(record).encode()))
        assert 0 < stored < plain * 2 / 3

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
