import time
from http import HTTPStatus

import httpx
import jwt
import pytest

from bot.adapters.http.app import app
from bot.adapters.http.auth.owner_auth import OwnerAuth
from bot.domain.models.command.config import Platform
from bot.infrastructure.access.access_identity import AccessUnavailableError, InvalidAssertionError
from bot.infrastructure.access.owner_tokens import OwnerTokens
from bot.infrastructure.platform.platform_supervisor import PlatformStatus

SECRET = b's' * 32
COOKIE = '__Host-owner'


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def identity(mocker):
    identity = mocker.AsyncMock()
    identity.email.return_value = 'Owner@panel.test'
    return identity


@pytest.fixture
def auth(identity, mocker):
    app.state.owner_auth = OwnerAuth(
        identity, OwnerTokens(SECRET), frozenset({'owner@panel.test'}), 'https://panel.test'
    )
    app.state.platforms = mocker.Mock()
    app.state.platforms.statuses.return_value = {Platform.WHATSAPP: PlatformStatus.UP}
    yield app.state.owner_auth
    del app.state.owner_auth, app.state.platforms


async def _get(path: str, **headers: str) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='https://api.test') as client:
        return await client.get(path, headers=headers)


async def _log_in() -> httpx.Response:
    return await _get('/v1/owner/session', **{'Cf-Access-Jwt-Assertion': 'signed'})


class TestSession:
    @pytest.mark.anyio
    async def test_the_owner_lands_on_the_panel_with_a_session(self, auth, identity):
        response = await _log_in()

        assert response.status_code == HTTPStatus.SEE_OTHER
        assert response.headers['location'] == 'https://panel.test/ops'
        assert auth.tokens.read(response.cookies[COOKIE])
        identity.email.assert_awaited_once_with('signed')

    @pytest.mark.anyio
    async def test_the_cookie_is_locked_to_the_api_host(self, auth):
        response = await _log_in()

        attributes = set(response.headers['set-cookie'].lower().split('; ')[1:])
        assert attributes == {'httponly', 'max-age=900', 'path=/', 'samesite=strict', 'secure'}

    @pytest.mark.anyio
    async def test_someone_else_cloudflare_let_in_is_refused(self, auth, identity):
        identity.email.return_value = 'guest@panel.test'

        response = await _log_in()

        assert response.status_code == HTTPStatus.FORBIDDEN
        assert 'set-cookie' not in response.headers

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('error', 'status'),
        [
            (InvalidAssertionError, HTTPStatus.UNAUTHORIZED),
            (AccessUnavailableError, HTTPStatus.SERVICE_UNAVAILABLE),
        ],
    )
    async def test_an_unproven_identity_is_refused(self, auth, identity, error, status):
        identity.email.side_effect = error

        response = await _log_in()

        assert response.status_code == status

    @pytest.mark.anyio
    async def test_a_request_that_skipped_cloudflare_is_refused(self, auth, identity):
        response = await _get('/v1/owner/session')

        assert response.status_code == HTTPStatus.UNAUTHORIZED
        identity.email.assert_not_awaited()

    @pytest.mark.anyio
    async def test_is_absent_while_owner_access_is_not_configured(self):
        response = await _log_in()

        assert response.status_code == HTTPStatus.NOT_FOUND


class TestScope:
    @pytest.mark.anyio
    async def test_the_owner_reads_the_platforms(self, auth):
        cookie = f'{COOKIE}={auth.tokens.issue("owner@panel.test")}'

        response = await _get('/v1/ops/platforms', Cookie=cookie)

        assert response.json() == [{'name': 'whatsapp', 'status': 'up'}]

    @pytest.mark.anyio
    @pytest.mark.parametrize('name', [COOKIE, '__Host-member'])
    async def test_a_member_session_is_refused(self, auth, name):
        claims = {'sub': 'x', 'role': 'admin', 'aud': 'member', 'exp': int(time.time()) + 60}
        cookie = f'{name}={jwt.encode(claims, SECRET, algorithm="HS256")}'

        response = await _get('/v1/ops/platforms', Cookie=cookie)

        assert response.status_code == HTTPStatus.UNAUTHORIZED

    @pytest.mark.anyio
    async def test_no_session_is_refused(self, auth):
        response = await _get('/v1/ops/platforms')

        assert response.status_code == HTTPStatus.UNAUTHORIZED

    @pytest.mark.anyio
    async def test_another_owner_scope_is_refused(self, auth):
        claims = {'sub': 'x', 'scope': 'curation', 'aud': 'owner', 'exp': int(time.time()) + 60}
        cookie = f'{COOKIE}={jwt.encode(claims, SECRET, algorithm="HS256")}'

        response = await _get('/v1/ops/platforms', Cookie=cookie)

        assert response.status_code == HTTPStatus.FORBIDDEN
