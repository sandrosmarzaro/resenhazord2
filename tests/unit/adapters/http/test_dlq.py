from datetime import UTC, datetime
from http import HTTPStatus

import httpx
import pytest
from aio_pika.exceptions import AMQPConnectionError

from bot.adapters.http.app import app
from bot.infrastructure.dead_letters import DeadLetter, DeadLetters
from bot.infrastructure.owner_tokens import OwnerTokens

SECRET = b's' * 32
ORIGIN = 'https://panel.test'


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def owner(mocker):
    app.state.owner_auth = mocker.Mock(tokens=OwnerTokens(SECRET), origin=ORIGIN)
    yield
    del app.state.owner_auth


@pytest.fixture
def letters(mocker, owner):
    letters = mocker.create_autospec(DeadLetters, instance=True)
    letters.replay.return_value = 1
    app.state.dead_letters = letters
    yield letters
    del app.state.dead_letters


async def _call(
    method: str, path: str = '', cookie: str | None = None, origin: str = ORIGIN, **options
) -> httpx.Response:
    session = OwnerTokens(SECRET).issue('owner@panel.test') if cookie is None else cookie
    transport = httpx.ASGITransport(app=app)
    headers = {'Cookie': f'__Host-owner={session}', 'Origin': origin}
    async with httpx.AsyncClient(transport=transport, base_url='http://core') as client:
        return await client.request(method, f'/v1/ops/dlq{path}', headers=headers, **options)


class TestList:
    @pytest.mark.anyio
    async def test_lists_what_failed_and_when(self, letters):
        failed_at = datetime(2026, 12, 26, 12, tzinfo=UTC)
        letters.preview.return_value = [
            DeadLetter('one', 'g@g.us', ',dl', failed_at),
            DeadLetter('two', 'g@g.us', '', None),
        ]

        response = await _call('GET')

        assert response.json() == [
            {'id': 'one', 'chat': 'g@g.us', 'text': ',dl', 'failed_at': '2026-12-26T12:00:00Z'},
            {'id': 'two', 'chat': 'g@g.us', 'text': '', 'failed_at': None},
        ]

    @pytest.mark.anyio
    async def test_does_not_exist_without_a_broker(self, owner):
        response = await _call('GET')

        assert response.status_code == HTTPStatus.NOT_FOUND


class TestReplay:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('replayed', 'status'), [(1, HTTPStatus.NO_CONTENT), (0, HTTPStatus.NOT_FOUND)]
    )
    async def test_runs_one_again(self, letters, replayed, status):
        letters.replay.return_value = replayed

        response = await _call('POST', '/replay', json={'id': 'one'})

        assert response.status_code == status
        letters.replay.assert_awaited_once_with('one')

    @pytest.mark.anyio
    @pytest.mark.parametrize('body', [{}, {'id': ''}, {'id': None}])
    async def test_never_runs_all_of_them(self, letters, body):
        response = await _call('POST', '/replay', json=body)

        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        letters.replay.assert_not_awaited()


class TestUnavailable:
    @pytest.mark.anyio
    @pytest.mark.parametrize('error', [AMQPConnectionError('down'), ConnectionRefusedError()])
    async def test_says_so_while_the_broker_is_down(self, letters, error):
        letters.preview.side_effect = error
        letters.replay.side_effect = error

        listed = await _call('GET')
        replayed = await _call('POST', '/replay', json={'id': 'one'})

        assert listed.status_code == replayed.status_code == HTTPStatus.SERVICE_UNAVAILABLE


class TestAccess:
    @pytest.mark.anyio
    async def test_only_the_owner_gets_in(self, letters):
        listed = await _call('GET', cookie='forged')
        replayed = await _call('POST', '/replay', cookie='forged', json={'id': 'one'})

        assert listed.status_code == replayed.status_code == HTTPStatus.UNAUTHORIZED
        letters.replay.assert_not_awaited()

    @pytest.mark.anyio
    async def test_refuses_a_replay_from_another_origin(self, letters):
        response = await _call('POST', '/replay', origin='https://evil.test', json={'id': 'one'})

        assert response.status_code == HTTPStatus.FORBIDDEN
        letters.replay.assert_not_awaited()
