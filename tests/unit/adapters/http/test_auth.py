import time
from dataclasses import replace
from http import HTTPStatus

import fakeredis
import httpx
import jwt
import pytest

from bot.adapters.http.app import app
from bot.adapters.http.auth.member_auth import MemberAuth
from bot.adapters.http.schemas.staff import LoginToken
from bot.application.chats.config_service import ConfigService
from bot.application.chats.group_names import GroupNames
from bot.application.chats.live_roles import LiveRoles
from bot.application.chats.member_groups import MemberGroups
from bot.application.commands.bot_switches import BotSwitches
from bot.domain.models.chats.chat_config import ChatConfig
from bot.domain.models.command.config import Platform
from bot.domain.models.people.member_session import MemberRole, MemberSession
from bot.domain.services.group.group_admin import GroupAdminService
from bot.infrastructure.access.login_links import LoginLinks
from bot.infrastructure.access.session_tokens import SessionTokens
from bot.infrastructure.access.write_limit import WriteLimit
from bot.infrastructure.database.switch_store import SqlSwitchStore
from bot.infrastructure.mongo.dev_list_store import MongoDevCheck

ORIGIN = 'https://panel.test'
COOKIE = '__Host-member'


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def standing(mocker):
    return mocker.AsyncMock(return_value=MemberRole.ADMIN)


@pytest.fixture
def names():
    return GroupNames()


@pytest.fixture
def auth(mocker, standing, names):
    store = mocker.AsyncMock(load=mocker.AsyncMock(return_value=ChatConfig()))
    known = mocker.AsyncMock(return_value={'120363@g.us': 'Resenha', '777@g.us': 'Bola'})
    roles = LiveRoles(GroupAdminService(store, MongoDevCheck()))
    roles.register(Platform.WHATSAPP, standing)
    app.state.member_auth = MemberAuth(
        tokens=SessionTokens(b's' * 32),
        links=LoginLinks(fakeredis.FakeAsyncRedis()),
        writes=WriteLimit(fakeredis.FakeAsyncRedis()),
        roles=roles,
        groups=MemberGroups(
            known, roles, names, ConfigService(store, BotSwitches(SqlSwitchStore()))
        ),
        origin=ORIGIN,
    )
    app.state.group_names = names
    yield app.state.member_auth
    del app.state.member_auth, app.state.group_names


@pytest.fixture
def session():
    return MemberSession(
        sub='5511999990000@s.whatsapp.net',
        chat='whatsapp:120363@g.us',
        role=MemberRole.ADMIN,
        login_at=int(time.time()),
    )


async def _request(method: str, path: str, **options) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='https://api.test') as client:
        return await client.request(method, path, **options)


async def _exchange(body: dict, origin: str | None = ORIGIN) -> httpx.Response:
    headers = {'Origin': origin} if origin else {}
    return await _request('POST', '/v1/auth/exchange', json=body, headers=headers)


async def _exchange_from(address: str, token: str) -> httpx.Response:
    headers = {'Origin': ORIGIN, 'Cf-Connecting-Ip': address}
    return await _request('POST', '/v1/auth/exchange', json={'token': token}, headers=headers)


class TestExchange:
    @pytest.mark.anyio
    async def test_a_login_token_becomes_a_session_cookie(self, auth, session):
        token = await auth.links.create(session)

        response = await _exchange({'token': token})

        assert response.status_code == HTTPStatus.NO_CONTENT
        assert auth.tokens.read(response.cookies[COOKIE]) == session

    @pytest.mark.anyio
    async def test_the_session_learns_the_name_of_its_group(self, auth, session, names, mocker):
        names.register(Platform.WHATSAPP, mocker.AsyncMock(return_value='Resenha'))
        token = await auth.links.create(session)

        response = await _exchange({'token': token})

        assert auth.tokens.read(response.cookies[COOKIE]).name == 'Resenha'

    @pytest.mark.anyio
    async def test_a_link_from_a_private_chat_opens_no_group(self, auth, session):
        newcomer = replace(session, chat='whatsapp:')
        token = await auth.links.create(newcomer)

        response = await _exchange({'token': token})

        assert auth.tokens.read(response.cookies[COOKIE]) == newcomer

    @pytest.mark.anyio
    async def test_the_cookie_is_locked_to_the_api_host(self, auth, session):
        token = await auth.links.create(session)

        response = await _exchange({'token': token})

        attributes = set(response.headers['set-cookie'].lower().split('; ')[1:])
        assert attributes == {'httponly', 'max-age=900', 'path=/', 'samesite=strict', 'secure'}

    @pytest.mark.anyio
    async def test_a_used_token_is_refused(self, auth, session):
        token = await auth.links.create(session)
        await _exchange({'token': token})

        response = await _exchange({'token': token})

        assert response.status_code == HTTPStatus.UNAUTHORIZED
        assert 'set-cookie' not in response.headers

    @pytest.mark.anyio
    @pytest.mark.parametrize('origin', [None, 'https://evil.test'])
    async def test_another_origin_is_refused_and_keeps_the_token(self, auth, session, origin):
        token = await auth.links.create(session)

        response = await _exchange({'token': token}, origin)

        assert response.status_code == HTTPStatus.FORBIDDEN
        assert await auth.links.redeem(token) == session

    @pytest.mark.anyio
    async def test_a_visitor_trying_too_often_waits_a_minute(self, auth, session):
        token = await auth.links.create(session)
        guesses = [await _exchange_from('203.0.113.7', 'wrong') for _ in range(5)]

        blocked = await _exchange_from('203.0.113.7', token)
        neighbor = await _exchange_from('203.0.113.8', token)

        assert {guess.status_code for guess in guesses} == {HTTPStatus.UNAUTHORIZED}
        assert blocked.status_code == HTTPStatus.TOO_MANY_REQUESTS
        assert blocked.headers['retry-after'] == '60'
        assert neighbor.status_code == HTTPStatus.NO_CONTENT

    @pytest.mark.anyio
    async def test_another_origin_never_uses_up_the_tries_of_a_visitor(self, auth, session):
        token = await auth.links.create(session)
        for _ in range(6):
            await _exchange({'token': token}, 'https://evil.test')

        response = await _exchange({'token': token})

        assert response.status_code == HTTPStatus.NO_CONTENT

    @pytest.mark.anyio
    async def test_a_body_carrying_authority_is_refused(self, auth, session):
        token = await auth.links.create(session)

        response = await _exchange({'token': token, 'role': 'admin'})

        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    @pytest.mark.anyio
    async def test_is_absent_while_the_panel_is_not_configured(self):
        response = await _exchange({'token': 'x'})

        assert response.status_code == HTTPStatus.NOT_FOUND


async def _renew(auth, session, origin: str = ORIGIN) -> httpx.Response:
    headers = {'Cookie': f'{COOKIE}={auth.tokens.issue(session)}', 'Origin': origin}
    return await _request('POST', '/v1/auth/renew', headers=headers)


class TestRenew:
    @pytest.mark.anyio
    async def test_reissues_the_session_with_the_role_of_now(self, auth, session, standing):
        standing.return_value = MemberRole.MEMBER

        response = await _renew(auth, session)

        assert response.status_code == HTTPStatus.NO_CONTENT
        renewed = auth.tokens.read(response.cookies[COOKIE])
        assert renewed == replace(session, role=MemberRole.MEMBER)
        standing.assert_awaited_once_with('120363@g.us', '5511999990000@s.whatsapp.net')

    @pytest.mark.anyio
    async def test_never_outlives_an_hour_from_the_login(self, auth, session):
        login_at = int(time.time()) - SessionTokens.MAX_SECONDS + 60

        response = await _renew(auth, replace(session, login_at=login_at))

        claims = jwt.decode(response.cookies[COOKIE], options={'verify_signature': False})
        assert claims['exp'] == login_at + SessionTokens.MAX_SECONDS

    @pytest.mark.anyio
    async def test_ends_the_session_of_someone_who_left(self, auth, session, standing):
        standing.return_value = None

        response = await _renew(auth, session)

        assert response.status_code == HTTPStatus.UNAUTHORIZED
        assert f'{COOKIE}=""' in response.headers['set-cookie']

    @pytest.mark.anyio
    async def test_keeps_the_session_while_the_platform_is_down(self, auth, session, standing):
        standing.side_effect = ConnectionError

        response = await _renew(auth, session)

        assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
        assert 'set-cookie' not in response.headers

    @pytest.mark.anyio
    async def test_needs_a_session(self, auth, standing):
        response = await _request('POST', '/v1/auth/renew', headers={'Origin': ORIGIN})

        assert response.status_code == HTTPStatus.UNAUTHORIZED
        standing.assert_not_awaited()

    @pytest.mark.anyio
    async def test_another_origin_is_refused(self, auth, session, standing):
        response = await _renew(auth, session, 'https://evil.test')

        assert response.status_code == HTTPStatus.FORBIDDEN
        standing.assert_not_awaited()


class TestMe:
    @pytest.mark.anyio
    async def test_shows_the_chat_and_role_of_the_session(self, auth, session):
        cookie = f'{COOKIE}={auth.tokens.issue(session)}'

        response = await _request('GET', '/v1/me', headers={'Cookie': cookie})

        assert response.status_code == HTTPStatus.OK
        assert response.json() == {'chat': 'whatsapp:120363@g.us', 'name': '', 'role': 'admin'}

    @pytest.mark.anyio
    @pytest.mark.parametrize('headers', [{}, {'Cookie': f'{COOKIE}=forged'}])
    async def test_needs_a_valid_session(self, auth, headers):
        response = await _request('GET', '/v1/me', headers=headers)

        assert response.status_code == HTTPStatus.UNAUTHORIZED

    @pytest.mark.anyio
    async def test_asks_who_came_from_a_private_chat_to_choose_a_group(self, auth, session):
        cookie = f'{COOKIE}={auth.tokens.issue(replace(session, chat="whatsapp:"))}'

        response = await _request('GET', '/v1/me', headers={'Cookie': cookie})

        assert response.status_code == HTTPStatus.CONFLICT


@pytest.fixture
def newcomer(auth, session):
    # Logged in from a private chat, with no group yet.
    newcomer = replace(session, chat='whatsapp:', role=MemberRole.MEMBER)
    return {'Cookie': f'{COOKIE}={auth.tokens.issue(newcomer)}', 'Origin': ORIGIN}


class TestGroups:
    @pytest.mark.anyio
    async def test_lists_the_groups_of_the_person(self, auth, newcomer):
        response = await _request('GET', '/v1/groups', headers=newcomer)

        assert response.json() == [
            {'chat': 'whatsapp:777@g.us', 'name': 'Bola', 'role': 'admin'},
            {'chat': 'whatsapp:120363@g.us', 'name': 'Resenha', 'role': 'admin'},
        ]

    @pytest.mark.anyio
    async def test_needs_a_session(self, auth, standing):
        response = await _request('GET', '/v1/groups')

        assert response.status_code == HTTPStatus.UNAUTHORIZED
        standing.assert_not_awaited()

    @pytest.mark.anyio
    async def test_limits_how_often_someone_looks(self, auth, newcomer):
        seen = [await _request('GET', '/v1/groups', headers=newcomer) for _ in range(31)]

        assert [one.status_code for one in seen[-2:]] == [
            HTTPStatus.OK,
            HTTPStatus.TOO_MANY_REQUESTS,
        ]


async def _choose(headers: dict[str, str], **body: str) -> httpx.Response:
    return await _request('POST', '/v1/auth/group', headers=headers, json=body)


class TestChooseGroup:
    @pytest.mark.anyio
    async def test_the_session_moves_to_the_group(self, auth, session, newcomer, names, mocker):
        names.register(Platform.WHATSAPP, mocker.AsyncMock(return_value='Resenha'))

        response = await _choose(newcomer, chat='whatsapp:120363@g.us')

        assert response.status_code == HTTPStatus.NO_CONTENT
        assert auth.tokens.read(response.cookies[COOKIE]) == replace(session, name='Resenha')

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        'chat',
        ['whatsapp:999@g.us', 'telegram:120363@g.us', '5511999990000@s.whatsapp.net', 'whatsapp:'],
    )
    async def test_refuses_a_group_the_bot_does_not_know(self, auth, newcomer, standing, chat):
        response = await _choose(newcomer, chat=chat)

        assert response.status_code == HTTPStatus.NOT_FOUND
        assert 'set-cookie' not in response.headers
        standing.assert_not_awaited()

    @pytest.mark.anyio
    async def test_refuses_who_is_not_in_the_group(self, auth, newcomer, standing):
        standing.return_value = None

        response = await _choose(newcomer, chat='whatsapp:120363@g.us')

        assert response.status_code == HTTPStatus.NOT_FOUND
        assert 'set-cookie' not in response.headers

    @pytest.mark.anyio
    async def test_waits_while_the_platform_cannot_say(self, auth, newcomer, standing):
        standing.side_effect = ConnectionError

        response = await _choose(newcomer, chat='whatsapp:120363@g.us')

        assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE

    @pytest.mark.anyio
    async def test_a_body_carrying_a_role_is_refused(self, auth, newcomer):
        response = await _choose(newcomer, chat='whatsapp:120363@g.us', role='admin')

        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    @pytest.mark.anyio
    async def test_another_origin_is_refused(self, auth, newcomer, standing):
        response = await _choose(
            {**newcomer, 'Origin': 'https://evil.test'}, chat='whatsapp:120363@g.us'
        )

        assert response.status_code == HTTPStatus.FORBIDDEN
        standing.assert_not_awaited()


class TestLogout:
    @pytest.mark.anyio
    async def test_clears_the_cookies_that_came_from_the_login(self, auth):
        response = await _request('POST', '/v1/auth/logout', headers={'Origin': ORIGIN})

        assert response.status_code == HTTPStatus.NO_CONTENT
        cleared = response.headers.get_list('set-cookie')
        assert [cookie.split('=')[0] for cookie in cleared] == [COOKIE, '__Host-staff']
        assert all('Max-Age=0' in cookie for cookie in cleared)

    @pytest.mark.anyio
    async def test_another_origin_is_refused(self, auth):
        response = await _request(
            'POST', '/v1/auth/logout', headers={'Origin': 'https://evil.test'}
        )

        assert response.status_code == HTTPStatus.FORBIDDEN


def test_the_login_token_stays_out_of_the_repr():
    assert 'abc123' not in repr(LoginToken(token='abc123'))


class TestBlockedAfterTheLogin:
    @pytest.mark.anyio
    async def test_the_session_ends(self, auth, session, mocker):
        cookie = f'{COOKIE}={auth.tokens.issue(session)}'
        ignores = mocker.patch.object(MemberGroups, 'ignores', return_value=True)

        response = await _request('GET', '/v1/me', headers={'Cookie': cookie})

        assert response.status_code == HTTPStatus.UNAUTHORIZED
        ignores.assert_called_once_with(session)
