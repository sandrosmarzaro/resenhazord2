from http import HTTPStatus

import httpx
import pytest

from bot.adapters.http.app import app
from bot.adapters.http.auth.owner_auth import OwnerAuth
from bot.application.usage.health_log import HealthLog
from bot.domain.models.usage.command_health import CommandHealth
from bot.infrastructure.access.owner_tokens import OwnerTokens

TOKENS = OwnerTokens(b's' * 32)
ADDRESS = '/v1/health/commands'


@pytest.fixture
def log(mocker):
    log = mocker.create_autospec(HealthLog, instance=True)
    log.of_last.return_value = [CommandHealth('short', 4, 3, 'TimeoutError')]
    return log


@pytest.fixture
async def anyone(mocker, log):
    auth = OwnerAuth(mocker.Mock(), TOKENS, frozenset(), 'https://panel.test')
    mocker.patch.object(app.state, 'owner_auth', auth, create=True)
    mocker.patch.object(app.state, 'health_log', log, create=True)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='https://api.test') as client:
        yield client


@pytest.fixture
def owner(anyone):
    anyone.headers['Cookie'] = f'__Host-owner={TOKENS.issue("owner@panel.test")}'
    return anyone


@pytest.mark.anyio
async def test_only_the_owner(anyone):
    assert (await anyone.get(ADDRESS)).status_code == HTTPStatus.UNAUTHORIZED


@pytest.mark.anyio
@pytest.mark.parametrize(('params', 'days'), [({}, 1), ({'days': 7}, 7)])
async def test_reads_the_period(owner, log, params, days):
    response = await owner.get(ADDRESS, params=params)

    assert response.json() == [
        {'name': 'short', 'runs': 4, 'failures': 3, 'common_error': 'TimeoutError'}
    ]
    log.of_last.assert_awaited_once_with(days)


@pytest.mark.anyio
async def test_no_further_than_what_is_kept(owner):
    response = await owner.get(ADDRESS, params={'days': 8})

    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT


@pytest.mark.anyio
async def test_there_is_none_without_redis(owner, mocker):
    mocker.patch.object(app.state, 'health_log', None)

    assert (await owner.get(ADDRESS)).status_code == HTTPStatus.NOT_FOUND
