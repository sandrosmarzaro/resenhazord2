import time
from datetime import UTC, date, datetime
from http import HTTPStatus

import httpx
import pytest
from fakeredis.aioredis import FakeRedis

from bot.adapters.http.app import app
from bot.adapters.http.auth.member_auth import MemberAuth
from bot.application.chats.live_roles import LiveRoles
from bot.application.chats.member_groups import MemberGroups
from bot.application.usage.usage_report import UsageReport
from bot.domain.commands.adult.hentai import HentaiCommand
from bot.domain.commands.fun.d20 import D20Command
from bot.domain.constants import BR_TIMEZONE
from bot.domain.models.chats.chat_config import ChatKey, ChatType
from bot.domain.models.people.member_session import MemberRole, MemberSession
from bot.domain.models.usage.traffic import Tally
from bot.domain.shared.command_registry import CommandRegistry
from bot.infrastructure.access.login_links import LoginLinks
from bot.infrastructure.access.session_tokens import SessionTokens
from bot.infrastructure.access.write_limit import WriteLimit
from bot.infrastructure.usage.moment_store import SqlMomentStore
from bot.infrastructure.usage.usage_store import SqlUsageStore
from tests.wiring import wired

TOKENS = SessionTokens(b's' * 32)
CHAT = ChatKey('whatsapp', '1@g.us', ChatType.GROUP)


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def store(mocker):
    store = mocker.create_autospec(SqlUsageStore, instance=True)
    store.ranking.return_value = [Tally(name='d20', count=3)]
    return store


@pytest.fixture
def moments(mocker):
    moments = mocker.create_autospec(SqlMomentStore, instance=True)
    moments.ranking.return_value = [Tally(name='d20', count=3)]
    return moments


@pytest.fixture(autouse=True)
def panel(mocker, store, moments):
    registry = CommandRegistry()
    registry.register(D20Command())
    registry.register(wired(HentaiCommand))
    redis = FakeRedis()
    app.state.member_auth = MemberAuth(
        TOKENS,
        LoginLinks(redis),
        WriteLimit(redis),
        mocker.Mock(spec=LiveRoles),
        mocker.Mock(spec=MemberGroups, **{'ignores.return_value': False}),
        'https://p.test',
    )
    app.state.usage_report = UsageReport(store, moments.ranking, registry, redis)
    yield
    del app.state.member_auth, app.state.usage_report


async def _get(path: str, cookie: str = '') -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='http://core') as client:
        return await client.get(path, headers={'Cookie': f'__Host-member={cookie}'})


def member() -> str:
    session = MemberSession(
        sub='whatsapp:5511',
        chat='whatsapp:1@g.us',
        role=MemberRole.MEMBER,
        login_at=int(time.time()),
    )
    return TOKENS.issue(session)


class TestChat:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('query', 'since'),
        [('?days=1', date(2026, 12, 26)), ('?days=7', date(2026, 12, 20)), ('', date.min)],
    )
    async def test_ranks_the_commands_of_the_sessions_chat(self, store, mocker, query, since):
        # 1 a.m. on the 27th in UTC is still the 26th in Brazil.
        clock = mocker.patch('bot.application.usage.usage_report.datetime')
        clock.now.side_effect = datetime(2026, 12, 27, 1, tzinfo=UTC).astimezone

        response = await _get(f'/v1/stats{query}', member())

        assert response.json() == [{'name': 'd20', 'count': 3}]
        store.ranking.assert_awaited_once_with(since, CHAT)

    @pytest.mark.anyio
    async def test_needs_a_session(self, store):
        response = await _get('/v1/stats')

        assert response.status_code == HTTPStatus.UNAUTHORIZED
        store.ranking.assert_not_awaited()

    @pytest.mark.anyio
    @pytest.mark.parametrize('days', ['0', '367', 'x'])
    async def test_refuses_other_periods(self, days):
        response = await _get(f'/v1/stats?days={days}', member())

        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


class TestPublic:
    @pytest.mark.anyio
    async def test_leaves_out_adult_and_removed_commands(self, moments):
        moments.ranking.return_value = [
            Tally(name='hentai', count=9),
            Tally(name='antigo', count=5),
            Tally(name='d20', count=3),
        ]

        response = await _get('/v1/public/ranking')

        assert response.json() == [{'name': 'd20', 'count': 3}]
        assert response.headers['Cache-Control'] == 'public, max-age=3600'

    @pytest.mark.anyio
    async def test_reads_the_database_once_an_hour(self, moments, mocker):
        clock = mocker.patch('bot.application.usage.usage_report.datetime')
        clock.now.side_effect = datetime(2026, 12, 30, 12, tzinfo=UTC).astimezone
        clock.combine = datetime.combine

        first = await _get('/v1/public/ranking')
        second = await _get('/v1/public/ranking')

        assert first.json() == second.json()
        moments.ranking.assert_awaited_once_with(datetime(2026, 12, 1, tzinfo=BR_TIMEZONE))

    @pytest.mark.anyio
    async def test_does_not_exist_without_redis(self, monkeypatch):
        monkeypatch.setattr(app.state, 'usage_report', None)

        response = await _get('/v1/public/ranking')

        assert response.status_code == HTTPStatus.NOT_FOUND
