from datetime import date
from http import HTTPStatus
from uuid import UUID

import httpx
import pytest

from bot.adapters.http.app import app
from bot.adapters.http.auth.owner_auth import OwnerAuth
from bot.application.chats.chat_directory import ChatDirectory, ChatUnavailableError
from bot.domain.models.chats.known_chat import ChatUse, KnownChat
from bot.domain.models.command.config import Platform
from bot.infrastructure.access.owner_tokens import OwnerTokens
from bot.infrastructure.database.chat_store import SqlChatLookup

ORIGIN = 'https://panel.test'
TOKENS = OwnerTokens(b's' * 32)
CHAT = KnownChat(UUID(int=1), Platform.WHATSAPP, '1@g.us', 'Resenha', date(2026, 12, 25))
ADDRESS = f'/v1/chats/{CHAT.id}'


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def store(mocker):
    store = mocker.create_autospec(SqlChatLookup, instance=True)
    store.find.return_value = CHAT
    store.ranked.return_value = [ChatUse(CHAT, 7)]
    return store


@pytest.fixture
def directory(mocker):
    return mocker.create_autospec(ChatDirectory, instance=True)


@pytest.fixture
async def anyone(mocker, store, directory):
    auth = OwnerAuth(mocker.Mock(), TOKENS, frozenset(), ORIGIN)
    mocker.patch.object(app.state, 'owner_auth', auth, create=True)
    mocker.patch.object(app.state, 'chats', directory, create=True)
    app.dependency_overrides[SqlChatLookup] = lambda: store
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='https://api.test') as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
def owner(anyone):
    anyone.headers['Cookie'] = f'__Host-owner={TOKENS.issue("owner@panel.test")}'
    anyone.headers['Origin'] = ORIGIN
    return anyone


@pytest.mark.anyio
@pytest.mark.parametrize(
    ('method', 'address'), [('GET', '/v1/chats'), ('POST', '/v1/chats/import'), ('DELETE', ADDRESS)]
)
async def test_nobody_gets_in_without_a_session(anyone, method, address):
    response = await anyone.request(method, address)

    assert response.status_code == HTTPStatus.UNAUTHORIZED


@pytest.mark.anyio
@pytest.mark.parametrize(('method', 'address'), [('POST', '/v1/chats/import'), ('DELETE', ADDRESS)])
async def test_a_write_comes_from_the_panel(owner, directory, method, address):
    response = await owner.request(method, address, headers={'Origin': 'https://other.test'})

    assert response.status_code == HTTPStatus.FORBIDDEN
    directory.leave.assert_not_awaited()


@pytest.mark.anyio
async def test_lists_the_groups_without_their_ids_in_the_platform(owner):
    response = await owner.get('/v1/chats')

    assert response.json() == [
        {
            'id': str(CHAT.id),
            'platform': 'whatsapp',
            'name': 'Resenha',
            'last_seen_on': '2026-12-25',
            'uses': 7,
        }
    ]


@pytest.mark.anyio
async def test_imports_now_and_tells_who_did_not_answer(owner, directory):
    directory.platforms = [Platform.WHATSAPP, Platform.DISCORD]
    directory.refresh.side_effect = lambda platform: platform is Platform.DISCORD

    response = await owner.post('/v1/chats/import')

    assert response.json() == {'failed': ['whatsapp']}


class TestLeave:
    @pytest.mark.anyio
    async def test_takes_the_bot_out(self, owner, directory):
        response = await owner.delete(ADDRESS)

        assert response.status_code == HTTPStatus.NO_CONTENT
        directory.leave.assert_awaited_once_with('owner', CHAT)

    @pytest.mark.anyio
    async def test_a_group_the_bot_is_not_in(self, owner, store):
        store.find.return_value = None

        assert (await owner.delete(ADDRESS)).status_code == HTTPStatus.NOT_FOUND

    @pytest.mark.anyio
    async def test_says_when_the_platform_refuses(self, owner, directory):
        directory.leave.side_effect = ChatUnavailableError

        assert (await owner.delete(ADDRESS)).status_code == HTTPStatus.SERVICE_UNAVAILABLE
