from http import HTTPStatus

import httpx
import pytest

from bot.adapters.http.app import app
from bot.adapters.http.auth.owner_auth import OwnerAuth
from bot.application.commands.bot_switches import BotSwitches
from bot.application.commands.switchable_commands import SwitchableCommands
from bot.domain.commands.base import Command
from bot.domain.models.chats.switches import Flag, Maintenance, Switches
from bot.domain.models.command.config import CommandConfig, CommandScope, Platform
from bot.domain.shared.command_registry import CommandRegistry
from bot.infrastructure.access.owner_tokens import OwnerTokens
from bot.infrastructure.database.flag_store import SqlFlagStore
from bot.infrastructure.database.switch_store import SqlSwitchStore

ORIGIN = 'https://panel.test'
OFF = Flag('short', enabled=False, platform=Platform.DISCORD, reason='YouTube fora do ar.')
WRITES = [
    ('PUT', '/v1/flags/short', {'enabled': False}),
    ('DELETE', '/v1/flags/short', None),
    ('PUT', '/v1/maintenance', {'enabled': True}),
]
READS = [('GET', '/v1/flags', None), ('GET', '/v1/maintenance', None)]


class _Stub(Command):
    def __init__(self, name: str, scope: CommandScope = CommandScope.PUBLIC) -> None:
        super().__init__()
        self._config = CommandConfig(name=name, scope=scope)

    @property
    def config(self) -> CommandConfig:
        return self._config

    @property
    def menu_description(self) -> str:
        return f'Sobre {self._config.name}.'

    async def execute(self, data, parsed):
        return []


@pytest.fixture
def switches(mocker):
    store = mocker.create_autospec(SqlSwitchStore, instance=True)
    switches = BotSwitches(store)
    # What the routes save is not read back.
    mocker.patch.object(switches, 'reload')
    switches.current = Switches((OFF,), Maintenance(enabled=True, message='Já volto.'))
    return switches


@pytest.fixture
def tokens():
    return OwnerTokens(b's' * 32)


@pytest.fixture
def flags(mocker):
    return mocker.create_autospec(SqlFlagStore, instance=True)


@pytest.fixture
async def anyone(mocker, switches, flags, tokens):
    registry = CommandRegistry()
    for stub in (
        _Stub('short'),
        _Stub('adm', CommandScope.ADMIN),
        _Stub('velho', CommandScope.DISABLED),
        *map(_Stub, ('menu', 'login', 'bug')),
    ):
        registry.register(stub)
    auth = OwnerAuth(mocker.Mock(), tokens, frozenset(), ORIGIN)
    mocker.patch.object(app.state, 'owner_auth', auth, create=True)
    mocker.patch.object(app.state, 'switches', switches, create=True)
    mocker.patch.dict(app.dependency_overrides, {SqlFlagStore: lambda: flags})
    mocker.patch.object(app.state, 'switchable_commands', SwitchableCommands(registry), create=True)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='https://api.test') as client:
        yield client


@pytest.fixture
def owner(anyone, tokens):
    anyone.headers['Cookie'] = f'__Host-owner={tokens.issue("owner@panel.test")}'
    anyone.headers['Origin'] = ORIGIN
    return anyone


class TestAccess:
    @pytest.mark.anyio
    @pytest.mark.parametrize(('method', 'address', 'body'), READS + WRITES)
    async def test_only_the_owner(self, anyone, method, address, body):
        response = await anyone.request(method, address, json=body)

        assert response.status_code == HTTPStatus.UNAUTHORIZED

    @pytest.mark.anyio
    @pytest.mark.parametrize(('method', 'address', 'body'), WRITES)
    async def test_a_write_comes_from_the_panel(self, owner, method, address, body):
        owner.headers['Origin'] = 'https://other.test'

        response = await owner.request(method, address, json=body)

        assert response.status_code == HTTPStatus.FORBIDDEN


class TestFlags:
    @pytest.mark.anyio
    async def test_lists_what_may_be_turned_off(self, owner):
        response = await owner.get('/v1/flags')

        answer = response.json()
        assert [command['name'] for command in answer['commands']] == [
            'agent',
            'web-chat',
            'adm',
            'short',
        ]
        assert answer['flags'] == [
            {
                'name': 'short',
                'enabled': False,
                'platform': 'discord',
                'reason': 'YouTube fora do ar.',
            }
        ]

    @pytest.mark.anyio
    async def test_sets_one(self, owner, flags):
        body = {'enabled': False, 'platform': 'discord', 'reason': ' YouTube fora do ar. '}

        response = await owner.put('/v1/flags/short', json=body)

        assert response.status_code == HTTPStatus.NO_CONTENT
        flags.set.assert_awaited_once_with('owner', OFF)

    @pytest.mark.anyio
    @pytest.mark.parametrize('name', ['menu', 'login', 'bug', 'velho', 'nada'])
    async def test_refuses_what_has_no_switch(self, owner, flags, name):
        response = await owner.put(f'/v1/flags/{name}', json={'enabled': False})

        assert response.status_code == HTTPStatus.NOT_FOUND
        flags.set.assert_not_awaited()

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('existed', 'status'), [(True, HTTPStatus.NO_CONTENT), (False, HTTPStatus.NOT_FOUND)]
    )
    async def test_clears_one(self, owner, flags, existed, status):
        flags.clear.return_value = existed

        response = await owner.delete('/v1/flags/short', params={'platform': 'discord'})

        assert response.status_code == status
        flags.clear.assert_awaited_once_with('owner', 'short', Platform.DISCORD)


class TestMaintenance:
    @pytest.mark.anyio
    async def test_reads_it(self, owner):
        response = await owner.get('/v1/maintenance')

        assert response.json() == {'enabled': True, 'message': 'Já volto.'}

    @pytest.mark.anyio
    async def test_sets_it(self, owner, switches):
        response = await owner.put('/v1/maintenance', json={'enabled': False})

        assert response.status_code == HTTPStatus.NO_CONTENT
        switches.store.set_maintenance.assert_awaited_once_with('owner', Maintenance())
