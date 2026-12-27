from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from bot.domain.models.usage.moment import Moment, Origin, Visit, VisitOutcome
from bot.domain.models.usage.traffic import Tally
from bot.domain.models.usage.usage_map import HourTally, Visitor
from bot.infrastructure.database.database import Database
from bot.infrastructure.database.models import Base
from bot.infrastructure.usage.moment_store import MomentFilter, SqlMomentStore
from bot.infrastructure.usage.visit_store import SqlVisitStore

# Midnight in Brasília is three in the morning here.
THREE = datetime(2026, 12, 27, 3, tzinfo=UTC)
BRAZIL = Origin('BR', 'America/Sao_Paulo')
ARGENTINA = Origin('AR', 'America/Buenos_Aires')


@pytest.fixture(autouse=True)
async def database(postgres_url):
    Database.reset()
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


class TestMap:
    @pytest.mark.anyio
    async def test_adds_up_by_the_hour_of_brasilia(self):
        store = SqlMomentStore()
        yesterday = THREE - timedelta(days=1)
        noon = THREE + timedelta(hours=12)

        await store.save([moment(), moment(ARGENTINA, runs=2), moment(hour=yesterday, runs=4)])
        await store.save([moment(hour=noon)])

        usage = await store.map(MomentFilter(yesterday))
        assert usage.hours == [
            HourTally(command='d20', hour=0, count=7),
            HourTally(command='d20', hour=12, count=1),
        ]
        assert usage.countries == [Tally(name='BR', count=6), Tally(name='AR', count=2)]

    @pytest.mark.anyio
    async def test_filters_and_still_offers_every_country(self):
        store = SqlMomentStore()
        await store.save(
            [
                moment(),
                moment(Origin(), runs=3),
                moment(ARGENTINA, platform='web'),
                moment(hour=THREE - timedelta(days=9)),
            ]
        )

        usage = await store.map(MomentFilter(THREE, 'whatsapp', ''))

        assert usage.hours == [HourTally(command='d20', hour=0, count=3)]
        assert usage.countries == [Tally(name='', count=3), Tally(name='BR', count=1)]

    @pytest.mark.anyio
    async def test_an_hour_only_grows(self):
        store = SqlMomentStore()

        for runs in (2, 5, 1):
            await store.save([moment(runs=runs)])
        await store.save([])

        assert (await store.map(MomentFilter(THREE))).countries == [Tally(name='BR', count=5)]


class TestRanking:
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
    async def test_the_busiest_first_until_they_are_forgotten(self):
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
        abuser = Visitor(address='2001:db8::1', asked=15, refused=5, last_hour=later)
        calm = Visitor(address='203.0.113.9', asked=2, refused=0, last_hour=THREE)

        assert await store.busiest(THREE) == [abuser, calm]

        await store.forget(before=later)

        assert await store.busiest(THREE) == [abuser.model_copy(update={'asked': 5})]

    @pytest.mark.anyio
    async def test_takes_more_rows_than_one_statement_holds(self, mocker):
        mocker.patch.object(SqlVisitStore, 'LISTED', 10_000)
        store = SqlVisitStore()
        crowd = [Visit(THREE, f'visitor {n}', '', VisitOutcome.REFUSED, 1) for n in range(9000)]

        await store.save(crowd)

        assert len(await store.busiest(THREE)) == len(crowd)
