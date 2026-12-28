from http import HTTPStatus

import httpx
import pytest

from bot.adapters.http.app import app
from bot.adapters.http.auth.owner_auth import OwnerAuth
from bot.adapters.http.endpoints.v1.staff.devs import dev_roster
from bot.application.chats.dev_roster import DevRoster
from bot.application.chats.people import People
from bot.domain.exceptions import GatewayTimeoutError
from bot.domain.models.command.config import Platform
from bot.domain.models.people.dev import Dev
from bot.infrastructure.access.owner_tokens import OwnerTokens

ORIGIN = 'https://panel.test'
TOKENS = OwnerTokens(b's' * 32)
DEV = Dev('discord:42', Platform.DISCORD)
READS = [('GET', '/v1/devs', None)]
WRITES = [
    ('POST', '/v1/devs', {'platform': 'discord', 'id': '42'}),
    ('DELETE', '/v1/devs/discord:42', None),
]


@pytest.fixture
def roster(mocker):
    roster = mocker.create_autospec(DevRoster, instance=True)
    roster.all.return_value = [DEV]
    return roster


@pytest.fixture
def people(mocker):
    return mocker.create_autospec(People, instance=True)


@pytest.fixture
async def anyone(mocker, roster, people):
    auth = OwnerAuth(mocker.Mock(), TOKENS, frozenset(), ORIGIN)
    mocker.patch.object(app.state, 'owner_auth', auth, create=True)
    mocker.patch.object(app.state, 'people', people, create=True)
    app.dependency_overrides[dev_roster] = lambda: roster
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='https://api.test') as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
def owner(anyone):
    anyone.headers['Cookie'] = f'__Host-owner={TOKENS.issue("owner@panel.test")}'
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


class TestDevs:
    @pytest.mark.anyio
    async def test_lists_them(self, owner):
        response = await owner.get('/v1/devs')

        assert response.json() == [{'id': 'discord:42', 'platform': 'discord'}]

    @pytest.mark.anyio
    async def test_adds_one_under_every_id(self, owner, people, roster):
        people.ids_of.return_value = ['5511@s.whatsapp.net', '77@lid']

        response = await owner.post('/v1/devs', json={'platform': 'whatsapp', 'id': ' 5511 '})

        assert response.status_code == HTTPStatus.NO_CONTENT
        people.ids_of.assert_awaited_once_with(Platform.WHATSAPP, '5511')
        roster.add.assert_awaited_once_with('owner', ['5511@s.whatsapp.net', '77@lid'])

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('answer', 'status'),
        [
            ({'return_value': []}, HTTPStatus.NOT_FOUND),
            (
                {'side_effect': GatewayTimeoutError('on_whatsapp')},
                HTTPStatus.SERVICE_UNAVAILABLE,
            ),
        ],
    )
    async def test_adds_nobody_it_cannot_find(self, owner, people, roster, answer, status):
        people.ids_of.configure_mock(**answer)

        response = await owner.post('/v1/devs', json={'platform': 'whatsapp', 'id': '5511'})

        assert response.status_code == status
        roster.add.assert_not_awaited()

    @pytest.mark.anyio
    async def test_a_person_belongs_to_one_platform(self, owner):
        response = await owner.post('/v1/devs', json={'platform': 'all', 'id': '42'})

        assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT

    @pytest.mark.anyio
    async def test_removes_one(self, owner, roster):
        response = await owner.delete('/v1/devs/discord:42')

        assert response.status_code == HTTPStatus.NO_CONTENT
        roster.remove.assert_awaited_once_with('owner', DEV)

    @pytest.mark.anyio
    async def test_only_removes_who_is_there(self, owner, roster):
        response = await owner.delete('/v1/devs/discord:43')

        assert response.status_code == HTTPStatus.NOT_FOUND
        roster.remove.assert_not_awaited()
