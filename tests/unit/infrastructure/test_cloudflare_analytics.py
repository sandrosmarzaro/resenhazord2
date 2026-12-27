import json
from http import HTTPStatus

import httpx
import pytest

from bot.domain.models.usage.traffic import Tally
from bot.infrastructure.usage.cloudflare_analytics import (
    AnalyticsUnavailableError,
    CloudflareAnalytics,
)

SQL_URL = 'https://api.cloudflare.com/client/v4/accounts/account/analytics_engine/sql'
GRAPHQL_URL = 'https://api.cloudflare.com/client/v4/graphql'
EVENT = {
    'clientRequestPath': '/admin',
    'clientCountryName': 'RU',
    'clientASNDescription': 'EXAMPLE-AS',
    'source': 'firewallCustom',
}


def _visits(country: str, count: int) -> dict:
    return {'count': count, 'dimensions': {'clientCountryName': country}}


def _zone(**nodes: list) -> dict:
    return {'data': {'viewer': {'zones': [nodes]}}, 'errors': None}


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def analytics():
    return CloudflareAnalytics('account', 'zone', 'site.test', 'secret-token')


@pytest.fixture
def probes(respx_mock):
    rows = {
        # Analytics Engine writes 64-bit sums as text.
        'SELECT SUM': [{'hits': '12'}],
        'SELECT blob2,': [{'blob2': '/.env', 'hits': '9'}, {'blob2': '/.git', 'hits': '3'}],
        'SELECT blob6, blob5,': [
            {'blob6': 'Sao Paulo', 'blob5': 'BR', 'hits': '2'},
            {'blob6': '', 'blob5': 'SG', 'hits': '1'},
        ],
    }

    def answer(request: httpx.Request) -> httpx.Response:
        query = request.content.decode()
        data = next((rows[start] for start in rows if query.startswith(start)), [])
        return httpx.Response(HTTPStatus.OK, json={'data': data})

    return respx_mock.post(SQL_URL).mock(side_effect=answer)


@pytest.fixture
def zone(respx_mock):
    return respx_mock.post(GRAPHQL_URL).respond(json=_zone(blocked0=[], visitors0=[]))


class TestProbes:
    @pytest.mark.anyio
    async def test_ranks_what_the_scanners_asked_for(self, analytics, probes, zone):
        traffic = await analytics.traffic(1)

        assert traffic.probes.total == 12
        assert traffic.probes.paths == [Tally(name='/.env', count=9), Tally(name='/.git', count=3)]
        assert traffic.probes.regions == [
            Tally(name='Sao Paulo, BR', count=2),
            Tally(name='SG', count=1),
        ]

    @pytest.mark.anyio
    async def test_asks_for_the_period_with_the_token(self, analytics, probes, zone):
        await analytics.traffic(1)

        requests = [call.request for call in probes.calls]
        assert all(b"NOW() - INTERVAL '1' DAY" in request.content for request in requests)
        assert {request.headers['Authorization'] for request in requests} == {'Bearer secret-token'}

    @pytest.mark.anyio
    async def test_a_period_without_probes_counts_zero(self, analytics, respx_mock, zone):
        respx_mock.post(SQL_URL, content__contains=b'SELECT SUM').respond(
            json={'data': [{'hits': None}]}
        )
        respx_mock.post(SQL_URL).respond(json={'data': []})

        traffic = await analytics.traffic(1)

        assert traffic.probes.total == 0


class TestZone:
    @pytest.mark.anyio
    async def test_adds_up_the_days(self, analytics, probes, respx_mock):
        unnamed = EVENT | {'clientASNDescription': None}
        respx_mock.post(GRAPHQL_URL).respond(
            json=_zone(
                blocked0=[EVENT, unnamed],
                blocked1=[EVENT],
                visitors0=[_visits('PT', 4), _visits('BR', 3)],
                visitors1=[_visits('BR', 5)],
            )
        )

        traffic = await analytics.traffic(2)

        assert (traffic.blocked.total, traffic.blocked.capped) == (3, False)
        assert traffic.blocked.countries == [Tally(name='RU', count=3)]
        assert traffic.blocked.networks == [
            Tally(name='EXAMPLE-AS', count=2),
            Tally(name='', count=1),
        ]
        assert traffic.visitors == [Tally(name='BR', count=8), Tally(name='PT', count=4)]

    @pytest.mark.anyio
    async def test_says_when_a_day_had_more_than_cloudflare_lists(
        self, analytics, probes, respx_mock
    ):
        respx_mock.post(GRAPHQL_URL).respond(json=_zone(blocked0=[EVENT] * 10_000, visitors0=[]))

        traffic = await analytics.traffic(1)

        assert traffic.blocked.capped

    @pytest.mark.anyio
    async def test_counts_only_the_visits_to_the_site(self, analytics, probes, zone):
        await analytics.traffic(1)

        query = json.loads(zone.calls.last.request.content)['query']
        assert 'zoneTag: "zone"' in query
        assert 'clientRequestHTTPHost: "site.test"' in query
        assert (
            '{clientRequestPath_notlike: "/.env%"}, {clientRequestPath_notlike: "/backup%"}'
            in query
        )


class TestUnavailable:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        'answer',
        [
            httpx.Response(HTTPStatus.FORBIDDEN),
            httpx.Response(HTTPStatus.OK, json={'data': None, 'errors': [{'message': 'no'}]}),
            httpx.Response(HTTPStatus.OK, json=_zone(blocked0=[])),
            httpx.Response(HTTPStatus.OK, text='not json'),
        ],
        ids=['refused', 'query error', 'missing node', 'not json'],
    )
    async def test_a_bad_answer_is_unavailable(self, analytics, probes, respx_mock, answer):
        respx_mock.post(GRAPHQL_URL).mock(return_value=answer)

        with pytest.raises(AnalyticsUnavailableError):
            await analytics.traffic(1)

    def test_the_token_stays_out_of_logs(self, analytics):
        assert 'secret-token' not in repr(analytics)
