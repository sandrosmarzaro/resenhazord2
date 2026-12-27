from datetime import UTC, datetime
from http import HTTPStatus

import httpx
import pytest
from fakeredis.aioredis import FakeRedis

from bot.adapters.http.app import app
from bot.domain.models.chats.link_state import LinkState, LinkStatus
from bot.infrastructure.access.owner_tokens import OwnerTokens
from bot.infrastructure.platform.whatsapp_link import WhatsAppLink

SECRET = b's' * 32
ORIGIN = 'https://panel.test'
AT = datetime(2026, 12, 26, 12, tzinfo=UTC)
# Nothing listens there, so a publish fails at once.
NO_BROKER = 'amqp://guest:guest@127.0.0.1:1/'


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture(autouse=True)
def owner(mocker):
    app.state.owner_auth = mocker.Mock(tokens=OwnerTokens(SECRET), origin=ORIGIN)
    yield
    del app.state.owner_auth


@pytest.fixture
def link():
    app.state.whatsapp_link = WhatsAppLink(FakeRedis(), NO_BROKER)
    yield app.state.whatsapp_link
    del app.state.whatsapp_link


async def _call(
    method: str, path: str = '', cookie: str | None = None, origin: str = ORIGIN
) -> httpx.Response:
    session = OwnerTokens(SECRET).issue('owner@panel.test') if cookie is None else cookie
    transport = httpx.ASGITransport(app=app)
    headers = {'Cookie': f'__Host-owner={session}', 'Origin': origin}
    async with httpx.AsyncClient(transport=transport, base_url='http://core') as client:
        return await client.request(method, f'/v1/ops/whatsapp{path}', headers=headers)


class TestRead:
    @pytest.mark.anyio
    async def test_knows_nothing_before_the_gateway_speaks(self, link):
        response = await _call('GET')

        assert response.json() == {'status': 'unknown', 'since': None, 'pairing_code': None}

    @pytest.mark.anyio
    async def test_shows_the_pairing_code(self, link):
        await link.record(LinkState(status=LinkStatus.LOST, since=AT))
        await link.record(LinkState(status=LinkStatus.PAIRING, since=AT, pairing_code='ABCD1234'))

        response = await _call('GET')

        assert response.json() == {
            'status': 'pairing',
            'since': '2026-12-26T12:00:00Z',
            'pairing_code': 'ABCD1234',
        }

    @pytest.mark.anyio
    async def test_drops_the_code_once_the_session_opens(self, link):
        await link.record(LinkState(status=LinkStatus.PAIRING, since=AT, pairing_code='ABCD1234'))
        await link.record(LinkState(status=LinkStatus.OPEN, since=AT))

        response = await _call('GET')

        assert (response.json()['status'], response.json()['pairing_code']) == ('open', None)

    @pytest.mark.anyio
    async def test_does_not_exist_without_a_gateway(self):
        response = await _call('GET')

        assert response.status_code == HTTPStatus.NOT_FOUND


class TestRepair:
    @pytest.mark.anyio
    async def test_asks_for_a_new_pairing(self, mocker, monkeypatch):
        link = mocker.create_autospec(WhatsAppLink, instance=True)
        link.repair.return_value = True
        monkeypatch.setattr(app.state, 'whatsapp_link', link, raising=False)

        response = await _call('POST', '/repair')

        assert response.status_code == HTTPStatus.ACCEPTED

    @pytest.mark.anyio
    @pytest.mark.parametrize('told', [[], [LinkStatus.OPEN], [LinkStatus.LOST, LinkStatus.PAIRING]])
    async def test_never_erases_a_session_that_is_not_lost(self, link, told):
        for status in told:
            await link.record(LinkState(status=status, since=AT))

        response = await _call('POST', '/repair')

        assert response.status_code == HTTPStatus.CONFLICT

    @pytest.mark.anyio
    async def test_can_be_asked_again_after_the_broker_was_down(self, link):
        await link.record(LinkState(status=LinkStatus.LOST, since=AT))

        response = await _call('POST', '/repair')

        assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
        assert (await link.read()).status is LinkStatus.LOST


class TestAccess:
    @pytest.mark.anyio
    async def test_only_the_owner_gets_in(self, link):
        read = await _call('GET', cookie='forged')
        repaired = await _call('POST', '/repair', cookie='forged')

        assert read.status_code == repaired.status_code == HTTPStatus.UNAUTHORIZED

    @pytest.mark.anyio
    async def test_refuses_a_repair_from_another_origin(self, link):
        response = await _call('POST', '/repair', origin='https://evil.test')

        assert response.status_code == HTTPStatus.FORBIDDEN
