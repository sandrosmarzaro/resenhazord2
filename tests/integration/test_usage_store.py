from datetime import date

import pytest
from sqlalchemy import text

from bot.domain.models.chats.chat_config import ChatKey, ChatType
from bot.domain.models.usage.traffic import Tally
from bot.domain.models.usage.usage import Usage
from bot.infrastructure.database.database import Database
from bot.infrastructure.database.models import Base
from bot.infrastructure.usage.usage_store import SqlUsageStore

ONE = ChatKey('whatsapp', '1@g.us', ChatType.GROUP)
OTHER = ChatKey('telegram', '1@g.us', ChatType.GROUP)
MONDAY = date(2026, 12, 21)
TUESDAY = date(2026, 12, 22)


@pytest.fixture
async def store(postgres_url):
    Database.reset()
    Database.configure(postgres_url)
    async with Database.engine().begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.execute(text('TRUNCATE chat CASCADE'))
    yield SqlUsageStore()
    await Database.close()


class TestSave:
    @pytest.mark.anyio
    async def test_the_same_totals_twice_count_once(self, store):
        usages = [Usage(ONE, 'd20', 2), Usage(OTHER, 'd20', 1)]

        await store.save(MONDAY, usages)
        await store.save(MONDAY, usages)

        assert await store.ranking(MONDAY) == [Tally(name='d20', count=3)]

    @pytest.mark.anyio
    async def test_a_day_only_grows(self, store):
        for count in (2, 5, 1):
            await store.save(MONDAY, [Usage(ONE, 'd20', count)])

        assert await store.ranking(MONDAY) == [Tally(name='d20', count=5)]

    @pytest.mark.anyio
    async def test_takes_an_empty_day(self, store):
        await store.save(MONDAY, [])

        assert await store.ranking(date.min) == []


class TestRanking:
    @pytest.mark.anyio
    async def test_sums_the_days_since_the_date_most_used_first(self, store):
        await store.save(MONDAY, [Usage(ONE, 'd20', 9), Usage(ONE, 'oi', 1)])
        await store.save(TUESDAY, [Usage(ONE, 'd20', 1), Usage(ONE, 'oi', 4)])

        assert await store.ranking(TUESDAY) == [
            Tally(name='oi', count=4),
            Tally(name='d20', count=1),
        ]
        assert await store.ranking(MONDAY) == [
            Tally(name='d20', count=10),
            Tally(name='oi', count=5),
        ]

    @pytest.mark.anyio
    async def test_reads_one_chat_on_one_platform(self, store):
        await store.save(MONDAY, [Usage(ONE, 'd20', 1), Usage(OTHER, 'oi', 1)])

        assert await store.ranking(date.min, OTHER) == [Tally(name='oi', count=1)]
