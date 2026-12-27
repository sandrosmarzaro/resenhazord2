from datetime import UTC, datetime, timedelta
from http import HTTPStatus

import httpx
import pytest

from bot.adapters.http.app import app
from bot.adapters.http.auth.staff_auth import Staff, staff
from bot.adapters.http.endpoints.v1.usage import usage
from bot.domain.models.people.owner_scope import DEV_SCOPES, OwnerScope
from bot.domain.models.usage.traffic import Tally
from bot.domain.models.usage.usage_map import HourTally, UsageMap, Visitor
from bot.infrastructure.usage.moment_store import MomentFilter, SqlMomentStore
from bot.infrastructure.usage.visit_store import SqlVisitStore

NOW = datetime(2026, 12, 27, 15, tzinfo=UTC)
MAP = UsageMap(
    hours=[HourTally(command='d20', hour=12, count=3)], countries=[Tally(name='BR', count=3)]
)
VISITOR = Visitor(address='203.0.113.9', asked=12, refused=2, last_hour=NOW)


@pytest.fixture(autouse=True)
def clock(mocker):
    mocker.patch.object(usage, 'datetime').now.return_value = NOW


@pytest.fixture
def moments(mocker):
    store = mocker.create_autospec(SqlMomentStore, instance=True)
    store.map.return_value = MAP
    return store


@pytest.fixture
def visits(mocker):
    store = mocker.create_autospec(SqlVisitStore, instance=True)
    store.busiest.return_value = [VISITOR]
    return store


@pytest.fixture
def people():
    return Staff('owner', frozenset(OwnerScope))


@pytest.fixture
async def client(mocker, moments, visits, people):
    overrides = {
        staff: lambda: people,
        SqlMomentStore: lambda: moments,
        SqlVisitStore: lambda: visits,
    }
    mocker.patch.dict(app.dependency_overrides, overrides)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='https://api.test') as client:
        yield client


class TestMap:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('query', 'wanted'),
        [
            ('', MomentFilter(NOW - timedelta(days=30))),
            (
                '?days=7&platform=web&country=AR',
                MomentFilter(NOW - timedelta(days=7), 'web', 'AR'),
            ),
            ('?country=', MomentFilter(NOW - timedelta(days=30), country='')),
        ],
    )
    async def test_filters_what_ran(self, client, moments, query, wanted):
        response = await client.get(f'/v1/usage/map{query}')

        assert response.json() == MAP.model_dump()
        moments.map.assert_awaited_once_with(wanted)


class TestVisitors:
    @pytest.mark.anyio
    async def test_the_owner_sees_them(self, client, visits):
        response = await client.get('/v1/usage/visitors?days=7')

        assert response.json() == [VISITOR.model_dump(mode='json')]
        visits.busiest.assert_awaited_once_with(NOW - timedelta(days=7))

    @pytest.mark.anyio
    async def test_no_further_than_what_is_kept(self, client):
        response = await client.get('/v1/usage/visitors?days=91')

        assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT


class TestDev:
    @pytest.fixture
    def people(self):
        return Staff('dev', DEV_SCOPES)

    @pytest.mark.anyio
    async def test_sees_the_map_and_no_visitor(self, client):
        assert (await client.get('/v1/usage/map')).status_code == HTTPStatus.OK
        assert (await client.get('/v1/usage/visitors')).status_code == HTTPStatus.FORBIDDEN
