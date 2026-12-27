from http import HTTPStatus

import fakeredis
import httpx
import pytest

from bot.adapters.http.app import app
from bot.application.usage.traffic_report import TrafficReport
from bot.domain.models.usage.traffic import Blocked, Probes, Tally, Traffic
from bot.infrastructure.access.owner_tokens import OwnerTokens
from bot.infrastructure.usage.cloudflare_analytics import (
    AnalyticsUnavailableError,
    CloudflareAnalytics,
)

SECRET = b's' * 32
TRAFFIC = Traffic(
    probes=Probes(
        total=1,
        paths=[Tally(name='/.env', count=1)],
        countries=[],
        regions=[],
        networks=[],
        addresses=[],
        user_agents=[],
    ),
    blocked=Blocked(total=0, capped=False, paths=[], countries=[], networks=[], sources=[]),
    visitors=[],
)


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def owner(mocker):
    app.state.owner_auth = mocker.Mock(tokens=OwnerTokens(SECRET))
    yield
    del app.state.owner_auth


@pytest.fixture
def analytics(mocker, owner):
    analytics = mocker.create_autospec(CloudflareAnalytics, instance=True)
    analytics.traffic.return_value = TRAFFIC
    app.state.traffic_report = TrafficReport(analytics, fakeredis.FakeAsyncRedis())
    yield analytics
    del app.state.traffic_report


async def _get(query: str = '', cookie: str | None = None) -> httpx.Response:
    session = OwnerTokens(SECRET).issue('owner@panel.test') if cookie is None else cookie
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='http://core') as client:
        headers = {'Cookie': f'__Host-owner={session}'}
        return await client.get(f'/v1/ops/traffic{query}', headers=headers)


class TestReadTraffic:
    @pytest.mark.anyio
    async def test_answers_the_last_week_by_default(self, analytics):
        response = await _get()

        assert response.status_code == HTTPStatus.OK
        assert response.json() == TRAFFIC.model_dump()
        analytics.traffic.assert_awaited_once_with(7)

    @pytest.mark.anyio
    async def test_asks_cloudflare_once_per_period(self, analytics, mocker):
        first = await _get('?days=1')
        again = await _get('?days=1')
        await _get('?days=2')

        assert again.json() == first.json()
        assert analytics.traffic.await_args_list == [mocker.call(1), mocker.call(2)]

    @pytest.mark.anyio
    async def test_a_failure_is_not_kept(self, analytics):
        analytics.traffic.side_effect = [AnalyticsUnavailableError, TRAFFIC]

        failed = await _get()
        answered = await _get()

        assert failed.status_code == HTTPStatus.SERVICE_UNAVAILABLE
        assert answered.status_code == HTTPStatus.OK

    @pytest.mark.anyio
    @pytest.mark.parametrize('days', ['0', '8', 'x'])
    async def test_refuses_another_period(self, analytics, days):
        response = await _get(f'?days={days}')

        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


class TestAccess:
    @pytest.mark.anyio
    async def test_only_the_owner_reads_it(self, analytics):
        response = await _get(cookie='forged')

        assert response.status_code == HTTPStatus.UNAUTHORIZED
        analytics.traffic.assert_not_awaited()

    @pytest.mark.anyio
    async def test_does_not_exist_without_the_cloudflare_settings(self, owner):
        response = await _get()

        assert response.status_code == HTTPStatus.NOT_FOUND
