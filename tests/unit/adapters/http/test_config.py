import time
from http import HTTPStatus

import fakeredis
import httpx
import pytest

from bot.adapters.http.app import app
from bot.adapters.http.auth.member_auth import MemberAuth
from bot.application.chats.chat_settings import ChatSettings
from bot.application.chats.live_roles import LiveRoles, RoleUnavailableError
from bot.application.chats.member_groups import MemberGroups
from bot.domain.commands.adult.hentai import HentaiCommand
from bot.domain.commands.bot.menu import MenuCommand
from bot.domain.commands.fun.d20 import D20Command
from bot.domain.commands.fun.oi import OiCommand
from bot.domain.models.chats.chat_config import (
    ChatConfig,
    ChatKey,
    ChatPolicy,
    ChatType,
    CommandToggle,
    DevAccess,
    Unblock,
)
from bot.domain.models.people.blocked_member import BlockedMember
from bot.domain.models.people.member_session import MemberRole, MemberSession
from bot.domain.services.config.togglable_commands import TogglableCommands
from bot.domain.shared.command_registry import CommandRegistry
from bot.infrastructure.access.login_links import LoginLinks
from bot.infrastructure.access.session_tokens import SessionTokens
from bot.infrastructure.access.write_limit import WriteLimit
from bot.ports.storage.config_store_port import ConfigStorePort
from tests.wiring import wired

ORIGIN = 'https://panel.test'
KEY = ChatKey(platform='whatsapp', native_id='120363@g.us', type=ChatType.GROUP)
BLOCKED = '5511888880000@s.whatsapp.net'
WRITES = [
    ('PUT', '/v1/config/overrides/d20', {'enabled': False}),
    ('DELETE', '/v1/config/overrides/d20', None),
    ('PUT', '/v1/config/policy', {'policy': 'curated'}),
    ('PUT', '/v1/config/dev-admin', {'enabled': False}),
    ('POST', '/v1/config/unblock', {'member': BLOCKED}),
]


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def store(mocker):
    store = mocker.create_autospec(ConfigStorePort, instance=True)
    store.load.return_value = ChatConfig(
        overrides={'d20': False}, blocked=(BlockedMember(key=BLOCKED),)
    )
    return store


@pytest.fixture
def roles(mocker):
    roles = mocker.create_autospec(LiveRoles, instance=True)
    roles.of.return_value = MemberRole.ADMIN
    return roles


@pytest.fixture(autouse=True)
def panel(mocker, store, roles):
    registry = CommandRegistry()
    for command in (OiCommand(), D20Command(), wired(HentaiCommand), MenuCommand(registry)):
        registry.register(command)
    redis = fakeredis.FakeAsyncRedis()
    app.state.chat_settings = ChatSettings(store, TogglableCommands(registry))
    app.state.member_auth = MemberAuth(
        SessionTokens(b's' * 32),
        LoginLinks(redis),
        WriteLimit(redis),
        roles,
        mocker.Mock(MemberGroups, **{'ignores.return_value': False}),
        ORIGIN,
    )
    yield
    del app.state.chat_settings, app.state.member_auth


async def _call(
    method: str,
    path: str,
    body: dict | None = None,
    role: MemberRole | None = MemberRole.ADMIN,
    origin: str = ORIGIN,
) -> httpx.Response:
    headers = {'Origin': origin}
    if role:
        session = MemberSession('5511@s.whatsapp.net', 'whatsapp:120363@g.us', role, _now())
        headers['Cookie'] = f'__Host-member={app.state.member_auth.tokens.issue(session)}'
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='https://api.test') as client:
        return await client.request(method, path, json=body, headers=headers)


def _now() -> int:
    return int(time.time())


class TestRead:
    @pytest.mark.anyio
    async def test_shows_what_works_in_the_chat(self):
        response = await _call('GET', '/v1/config')

        config = response.json()
        assert (config['policy'], config['dev_admin']) == ('open', False)
        states = {
            command['name']: (command['enabled'], command['overridden'], command['nsfw'])
            for command in config['commands']
        }
        assert states['d20'] == (False, True, False)
        assert states['oi'] == (True, False, False)
        assert states['hentai'] == (False, False, True)

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('role', 'blocked'),
        [(MemberRole.ADMIN, [BLOCKED]), (MemberRole.DEV, [BLOCKED]), (MemberRole.MEMBER, [])],
    )
    async def test_only_who_manages_the_chat_sees_who_is_blocked(self, role, blocked):
        response = await _call('GET', '/v1/config', role=role)

        assert response.json()['blocked'] == blocked

    @pytest.mark.anyio
    async def test_needs_a_session(self):
        response = await _call('GET', '/v1/config', role=None)

        assert response.status_code == HTTPStatus.UNAUTHORIZED


class TestWrite:
    @pytest.mark.anyio
    async def test_turns_a_command_on_and_off_by_any_of_its_names(self, store):
        response = await _call('PUT', '/v1/config/overrides/D20', {'enabled': True})

        assert response.status_code == HTTPStatus.NO_CONTENT
        store.apply.assert_awaited_once_with(KEY, CommandToggle('d20', enabled=True))

    @pytest.mark.anyio
    async def test_returns_a_command_to_the_policy(self, store):
        await _call('DELETE', '/v1/config/overrides/d20')

        store.apply.assert_awaited_once_with(KEY, CommandToggle('d20', enabled=None))

    @pytest.mark.anyio
    @pytest.mark.parametrize('command', ['nothing', 'nsfw', 'random'])
    async def test_refuses_what_is_not_a_command(self, store, command):
        response = await _call('PUT', f'/v1/config/overrides/{command}', {'enabled': True})

        assert response.status_code == HTTPStatus.NOT_FOUND
        store.apply.assert_not_awaited()

    @pytest.mark.anyio
    async def test_changes_the_policy(self, store):
        await _call('PUT', '/v1/config/policy', {'policy': 'curated'})

        store.apply.assert_awaited_once_with(KEY, ChatPolicy.CURATED)

    @pytest.mark.anyio
    async def test_unblocks_a_member(self, store):
        await _call('POST', '/v1/config/unblock', {'member': BLOCKED})

        store.apply.assert_awaited_once_with(KEY, Unblock((BlockedMember(key=BLOCKED),)))


class TestDevAccess:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('role', 'enabled', 'status'),
        [
            (MemberRole.ADMIN, True, HTTPStatus.NO_CONTENT),
            (MemberRole.DEV, False, HTTPStatus.NO_CONTENT),
            (MemberRole.DEV, True, HTTPStatus.FORBIDDEN),
        ],
    )
    async def test_a_dev_only_turns_it_off(self, store, roles, role, enabled, status):
        roles.of.return_value = role

        response = await _call('PUT', '/v1/config/dev-admin', {'enabled': enabled})

        assert response.status_code == status
        written = [call.args for call in store.apply.await_args_list]
        assert written == ([(KEY, DevAccess(enabled))] if response.is_success else [])


class TestAuthority:
    @pytest.mark.anyio
    @pytest.mark.parametrize('write', WRITES)
    @pytest.mark.parametrize('now', [MemberRole.MEMBER, None])
    async def test_a_role_lost_in_the_chat_stops_working(self, store, roles, now, write):
        roles.of.return_value = now

        response = await _call(*write)

        assert response.status_code == HTTPStatus.FORBIDDEN
        assert not [call for call in store.mock_calls if call[0] != 'load']

    @pytest.mark.anyio
    @pytest.mark.parametrize(('method', 'path', 'body'), WRITES)
    async def test_needs_a_session(self, method, path, body):
        response = await _call(method, path, body, role=None)

        assert response.status_code == HTTPStatus.UNAUTHORIZED

    @pytest.mark.anyio
    async def test_refuses_another_origin(self):
        response = await _call(*WRITES[0], origin='https://evil.test')

        assert response.status_code == HTTPStatus.FORBIDDEN

    @pytest.mark.anyio
    async def test_refuses_while_the_platform_cannot_confirm_the_role(self, roles):
        roles.of.side_effect = RoleUnavailableError('whatsapp')

        response = await _call(*WRITES[0])

        assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE

    @pytest.mark.anyio
    async def test_refuses_an_unknown_field(self):
        response = await _call(
            'PUT', '/v1/config/overrides/d20', {'enabled': True, 'role': 'admin'}
        )

        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    @pytest.mark.anyio
    async def test_slows_down_who_writes_too_much(self):
        for _ in range(WriteLimit.CHANGES.writes):
            await _call(*WRITES[0])

        response = await _call(*WRITES[0])

        assert response.status_code == HTTPStatus.TOO_MANY_REQUESTS
        assert response.headers['Retry-After'] == '60'
