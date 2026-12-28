import time
from datetime import date
from http import HTTPStatus
from uuid import UUID

import httpx
import pytest
from fakeredis.aioredis import FakeRedis

from bot.adapters.http.app import app
from bot.adapters.http.auth.member_auth import MemberAuth
from bot.application.agent.curation import Curation
from bot.application.chats.live_roles import LiveRoles
from bot.application.chats.member_groups import MemberGroups
from bot.domain.commands.base import Command
from bot.domain.models.agent.curation_item import CurationItem, CurationSource
from bot.domain.models.agent.retrieved_example import RetrievedExample
from bot.domain.models.command.config import ArgType, CommandConfig, CommandScope, Platform
from bot.domain.models.people.member_session import MemberRole, MemberSession
from bot.domain.models.people.owner_scope import OwnerScope
from bot.domain.shared.command_registry import CommandRegistry
from bot.infrastructure.access.login_links import LoginLinks
from bot.infrastructure.access.owner_tokens import OwnerTokens
from bot.infrastructure.access.session_tokens import SessionTokens
from bot.infrastructure.access.write_limit import WriteLimit
from bot.infrastructure.agent.curation_store import SqlCurationInbox, SqlCurationVerdicts
from bot.ports.agent.example_index_port import ExampleIndexError, ExampleIndexPort

SECRET = b's' * 32
ORIGIN = 'https://panel.test'
ITEMS = '/v1/curation/items'
ITEM = CurationItem(
    UUID(int=1), CurationSource.LOW_CONFIDENCE, 'toca rock', ',música rock', 0.4, date(2026, 12, 26)
)
DENIED = CurationItem(
    UUID(int=2), CurationSource.DENIED, 'toca rock', ',carro', None, date(2026, 12, 26)
)
SUGGESTION = {'text': 'toca um rock', 'command': 'música  rock'}
OWNER_CALLS = [
    ('GET', ITEMS, None),
    ('POST', f'{ITEMS}/{ITEM.id}/approve', {}),
    ('DELETE', f'{ITEMS}/{ITEM.id}', None),
]


class _Stub(Command):
    def __init__(self, config: CommandConfig) -> None:
        super().__init__()
        self._config = config

    @property
    def config(self) -> CommandConfig:
        return self._config

    @property
    def menu_description(self) -> str:
        return ''

    async def execute(self, data, parsed):
        return []


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def store(mocker):
    store = mocker.Mock(
        inbox=mocker.create_autospec(SqlCurationInbox, instance=True),
        verdicts=mocker.create_autospec(SqlCurationVerdicts, instance=True),
    )
    pending = {item.id: item for item in (ITEM, DENIED)}
    store.inbox.pending.return_value = list(pending.values())
    store.verdicts.reject.side_effect = lambda item_id: item_id in pending

    async def approve(item_id, publish):
        if item_id not in pending:
            return False
        await publish(pending[item_id])
        return True

    store.verdicts.approve.side_effect = approve
    return store


@pytest.fixture
def index(mocker):
    return mocker.create_autospec(ExampleIndexPort, instance=True)


@pytest.fixture(autouse=True)
def panel(mocker, store, index):
    registry = CommandRegistry()
    for config in (
        CommandConfig('oi', platforms=[Platform.ALL]),
        CommandConfig('música', args=ArgType.OPTIONAL, platforms=[Platform.ALL]),
        CommandConfig('adm', platforms=[Platform.DISCORD]),
        CommandConfig('login', scope=CommandScope.ADMIN, private=True),
        CommandConfig('velho', scope=CommandScope.DISABLED),
    ):
        registry.register(_Stub(config))
    redis = FakeRedis()
    app.state.member_auth = MemberAuth(
        SessionTokens(SECRET),
        LoginLinks(redis),
        WriteLimit(redis),
        mocker.Mock(LiveRoles),
        mocker.Mock(MemberGroups, **{'ignores.return_value': False}),
        ORIGIN,
    )
    app.state.owner_auth = mocker.Mock(tokens=OwnerTokens(SECRET), origin=ORIGIN)
    app.state.curation = Curation(store.inbox, store.verdicts, registry, index)
    yield
    del app.state.member_auth, app.state.owner_auth, app.state.curation


def member(role: MemberRole = MemberRole.MEMBER) -> str:
    session = MemberSession('whatsapp:5511', 'whatsapp:1@g.us', role, int(time.time()))
    return f'__Host-member={SessionTokens(SECRET).issue(session)}'


def owner() -> str:
    return f'__Host-owner={OwnerTokens(SECRET).issue("owner@panel.test")}'


async def _call(
    method: str, path: str, body: dict | None = None, *, cookie: str = '', origin: str = ORIGIN
) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    headers = {'Cookie': cookie, 'Origin': origin}
    async with httpx.AsyncClient(transport=transport, base_url='http://core') as client:
        return await client.request(method, path, json=body, headers=headers)


class TestCommands:
    @pytest.mark.anyio
    async def test_lists_what_runs_on_the_platform_of_the_chat(self):
        response = await _call('GET', '/v1/commands', cookie=member())

        assert response.json() == ['música', 'oi']

    @pytest.mark.anyio
    async def test_needs_a_session(self):
        response = await _call('GET', '/v1/commands')

        assert response.status_code == HTTPStatus.UNAUTHORIZED


class TestSuggest:
    @pytest.mark.anyio
    @pytest.mark.parametrize('role', list(MemberRole))
    async def test_any_member_suggests(self, store, role):
        response = await _call('POST', '/v1/suggestions', SUGGESTION, cookie=member(role))

        assert response.status_code == HTTPStatus.NO_CONTENT
        [item] = [call.args[0] for call in store.inbox.add.await_args_list]
        assert (item.source, item.text, item.command, item.confidence) == (
            CurationSource.SUGGESTION,
            'toca um rock',
            ',música rock',
            None,
        )

    @pytest.mark.anyio
    async def test_hides_who_the_suggestion_names(self, store):
        body = {'text': 'música pra @ana', 'command': ',música @ana'}

        await _call('POST', '/v1/suggestions', body, cookie=member())

        [item] = [call.args[0] for call in store.inbox.add.await_args_list]
        assert (item.text, item.command) == ('música pra [pessoa]', ',música [pessoa]')

    @pytest.mark.anyio
    async def test_drops_a_text_that_is_only_a_mention(self, store):
        body = {**SUGGESTION, 'text': '@ana'}

        response = await _call('POST', '/v1/suggestions', body, cookie=member())

        assert response.status_code == HTTPStatus.NO_CONTENT
        store.inbox.add.assert_not_awaited()

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        'change',
        [
            {'command': ',nada'},
            {'command': ' , '},
            {'command': ',login'},
            {'command': ',velho'},
            {'command': 'x' * 101},
            {'text': 'oi'},
            {'text': '     '},
            {'text': 'x' * 201},
            {'sub': 'whatsapp:5522'},
        ],
    )
    async def test_refuses_what_cannot_become_an_example(self, store, change):
        response = await _call('POST', '/v1/suggestions', {**SUGGESTION, **change}, cookie=member())

        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        store.inbox.add.assert_not_awaited()

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('cookie', 'origin', 'status'),
        [
            ('', ORIGIN, HTTPStatus.UNAUTHORIZED),
            (None, 'https://evil.test', HTTPStatus.FORBIDDEN),
        ],
    )
    async def test_needs_a_session_and_the_panels_origin(self, store, cookie, origin, status):
        cookie = member() if cookie is None else cookie

        response = await _call('POST', '/v1/suggestions', SUGGESTION, cookie=cookie, origin=origin)

        assert response.status_code == status
        store.inbox.add.assert_not_awaited()

    @pytest.mark.anyio
    async def test_takes_twenty_a_day_from_each_person(self, store):
        for _ in range(20):
            await _call('POST', '/v1/suggestions', SUGGESTION, cookie=member())

        response = await _call('POST', '/v1/suggestions', SUGGESTION, cookie=member())

        assert response.status_code == HTTPStatus.TOO_MANY_REQUESTS
        assert response.headers['Retry-After'] == '86400'
        assert store.inbox.add.await_count == 20


class TestList:
    @pytest.mark.anyio
    async def test_shows_the_owner_what_is_pending(self):
        response = await _call('GET', ITEMS, cookie=owner())

        assert response.json()[0] == {
            'id': str(ITEM.id),
            'source': 'low_confidence',
            'text': 'toca rock',
            'command': ',música rock',
            'confidence': 0.4,
            'day': '2026-12-26',
        }


class TestApprove:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('item', 'body', 'command'),
        [
            (ITEM, {}, ',música rock'),
            (ITEM, {'command': '/oi'}, ',oi'),
            (DENIED, {'command': ',música rock'}, ',música rock'),
        ],
    )
    async def test_indexes_the_example(self, index, item, body, command):
        response = await _call('POST', f'{ITEMS}/{item.id}/approve', body, cookie=owner())

        assert response.status_code == HTTPStatus.NO_CONTENT
        index.add.assert_awaited_once_with(RetrievedExample('toca rock', command))

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('item', 'body'),
        [
            (DENIED, {}),
            (ITEM, {'command': ',nada'}),
            (ITEM, {'command': ''}),
            (ITEM, {'text': 'outro'}),
        ],
    )
    async def test_refuses_without_a_command_that_exists(self, index, item, body):
        response = await _call('POST', f'{ITEMS}/{item.id}/approve', body, cookie=owner())

        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        index.add.assert_not_awaited()

    @pytest.mark.anyio
    async def test_says_when_the_item_is_gone(self):
        response = await _call('POST', f'{ITEMS}/{UUID(int=9)}/approve', {}, cookie=owner())

        assert response.status_code == HTTPStatus.NOT_FOUND

    @pytest.mark.anyio
    async def test_says_when_the_index_is_down(self, index):
        index.add.side_effect = ExampleIndexError

        response = await _call('POST', f'{ITEMS}/{ITEM.id}/approve', {}, cookie=owner())

        assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE

    @pytest.mark.anyio
    async def test_says_when_there_is_no_index(self, store, monkeypatch):
        registry = app.state.curation._registry
        monkeypatch.setattr(
            app.state, 'curation', Curation(store.inbox, store.verdicts, registry, None)
        )

        response = await _call('POST', f'{ITEMS}/{ITEM.id}/approve', {}, cookie=owner())

        assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE


class TestReject:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('item_id', 'status'),
        [(ITEM.id, HTTPStatus.NO_CONTENT), (UUID(int=9), HTTPStatus.NOT_FOUND)],
    )
    async def test_drops_the_item(self, store, item_id, status):
        response = await _call('DELETE', f'{ITEMS}/{item_id}', cookie=owner())

        assert response.status_code == status
        store.verdicts.reject.assert_awaited_once_with(item_id)


class TestOwnerOnly:
    @pytest.mark.anyio
    @pytest.mark.parametrize(('method', 'path', 'body'), OWNER_CALLS)
    async def test_a_member_never_gets_in(self, store, method, path, body):
        response = await _call(method, path, body, cookie=member(MemberRole.ADMIN))

        assert response.status_code == HTTPStatus.UNAUTHORIZED
        assert not store.mock_calls

    @pytest.mark.anyio
    @pytest.mark.parametrize(('method', 'path', 'body'), OWNER_CALLS)
    async def test_needs_the_curation_scope(self, store, mocker, method, path, body):
        tokens = mocker.patch.object(app.state.owner_auth, 'tokens')
        tokens.read.return_value = {OwnerScope.OPS}

        response = await _call(method, path, body, cookie=owner())

        assert response.status_code == HTTPStatus.FORBIDDEN
        assert not store.mock_calls

    @pytest.mark.anyio
    @pytest.mark.parametrize(('method', 'path', 'body'), OWNER_CALLS[1:])
    async def test_refuses_a_write_from_another_origin(self, store, method, path, body):
        response = await _call(method, path, body, cookie=owner(), origin='https://evil.test')

        assert response.status_code == HTTPStatus.FORBIDDEN
        assert not store.mock_calls
