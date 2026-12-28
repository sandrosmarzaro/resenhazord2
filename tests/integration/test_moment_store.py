from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, text

from bot.domain.models.usage.moment import Moment, Origin, Visit, VisitOutcome
from bot.domain.models.usage.tally import Tally
from bot.infrastructure.database.database import Database, database_session
from bot.infrastructure.database.models import Base
from bot.infrastructure.usage.moment_store import SqlMomentStore
from bot.infrastructure.usage.moment_tables import ChatVisitRow
from bot.infrastructure.usage.visit_store import SqlVisitStore

# Midnight in Brasília is three in the morning here.
THREE = datetime(2026, 12, 27, 3, tzinfo=UTC)
BRAZIL = Origin('BR', 'America/Sao_Paulo')


@pytest.fixture(autouse=True)
async def database(postgres_url):
    Database.configure(postgres_url)
    async with Database.engine().begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.execute(text('TRUNCATE command_moment, chat_visit'))
    yield
    await Database.close()


def moment(origin=BRAZIL, *, hour=THREE, platform='whatsapp', runs=1):
    return Moment(hour, platform, 'd20', origin, runs=runs, failures=0)


def menu(*, runs, failures=0, hour=THREE):
    return Moment(hour, 'web', 'menu', BRAZIL, runs=runs, failures=failures)


async def visits_kept():
    asked = select(ChatVisitRow.address, func.sum(ChatVisitRow.count)).group_by(
        ChatVisitRow.address
    )
    async with database_session() as session:
        return dict((await session.execute(asked)).tuples().all())


class TestRanking:
    @pytest.mark.anyio
    async def test_an_hour_only_grows(self):
        store = SqlMomentStore()

        for runs in (2, 5, 1):
            await store.save([moment(runs=runs)])
        await store.save([])

        assert await store.ranking(THREE) == [Tally(name='d20', count=5)]

    @pytest.mark.anyio
    async def test_adds_up_every_platform_without_the_failures(self):
        store = SqlMomentStore()
        await store.save([moment(), moment(platform='web', runs=2), menu(runs=9, failures=5)])

        assert await store.ranking(THREE) == [
            Tally(name='menu', count=4),
            Tally(name='d20', count=3),
        ]

    @pytest.mark.anyio
    async def test_leaves_out_what_only_failed_or_is_old(self):
        store = SqlMomentStore()
        await store.save([menu(runs=2, failures=2), moment(hour=THREE - timedelta(hours=1))])

        assert await store.ranking(THREE) == []


class TestVisits:
    @pytest.mark.anyio
    async def test_are_kept_once_until_they_are_forgotten(self):
        store = SqlVisitStore()
        later = THREE + timedelta(hours=1)
        visits = [
            Visit(THREE, '203.0.113.9', 'd20', VisitOutcome.REPLY, 2),
            Visit(THREE, '2001:db8::1', 'd20', VisitOutcome.REPLY, 10),
            Visit(later, '2001:db8::1', '', VisitOutcome.REFUSED, 5),
        ]
        for _ in range(2):
            await store.save(visits)
        await store.save([])

        assert await visits_kept() == {'2001:db8::1': 15, '203.0.113.9': 2}

        await store.forget(before=later)

        assert await visits_kept() == {'2001:db8::1': 5}

    @pytest.mark.anyio
    async def test_takes_more_rows_than_one_statement_holds(self):
        store = SqlVisitStore()
        crowd = [Visit(THREE, f'visitor {n}', '', VisitOutcome.REFUSED, 1) for n in range(9000)]

        await store.save(crowd)

        assert len(await visits_kept()) == len(crowd)
