from datetime import UTC, datetime
from http import HTTPStatus

import httpx
import pytest
from aio_pika.exceptions import AMQPConnectionError

from bot.adapters.http.app import app
from bot.application.chats.group_names import GroupNames
from bot.infrastructure.access.owner_tokens import OwnerTokens
from bot.infrastructure.broker.dead_letters import DeadLetter, DeadLetters, LetterAction

SECRET = b's' * 32
ORIGIN = 'https://panel.test'
BOTH = {'actions': {'one': 'replay', 'two': 'delete'}}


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
    letters.settle.return_value = 1
    names = mocker.create_autospec(GroupNames, instance=True)
    names.of.return_value = {'g@g.us': 'Resenha'}
    app.state.dead_letters = letters
    app.state.group_names = names
    yield letters
    del app.state.dead_letters
    del app.state.group_names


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
    async def test_lists_what_failed_where_and_when(self, letters):
        failed_at = datetime(2026, 12, 26, 12, tzinfo=UTC)
        letters.preview.return_value = [
            DeadLetter('one', 'g@g.us', ',dl', failed_at, 'Ana'),
            DeadLetter('two', '1@lid', '', None),
        ]

        response = await _call('GET')

        app.state.group_names.of.assert_awaited_once_with('whatsapp', {'g@g.us', '1@lid'})
        assert response.json() == [
            {
                'id': 'one',
                'chat': 'g@g.us',
                'text': ',dl',
                'failed_at': '2026-12-26T12:00:00Z',
                'sender': 'Ana',
                'chat_name': 'Resenha',
            },
            {
                'id': 'two',
                'chat': '1@lid',
                'text': '',
                'failed_at': None,
                'sender': None,
                'chat_name': None,
            },
        ]

    @pytest.mark.anyio
    async def test_does_not_exist_without_a_broker(self, owner):
        response = await _call('GET')

        assert response.status_code == HTTPStatus.NOT_FOUND


class TestSettle:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('settled', 'status'), [(2, HTTPStatus.NO_CONTENT), (0, HTTPStatus.NOT_FOUND)]
    )
    async def test_replays_and_deletes_the_chosen_ones(self, letters, settled, status):
        letters.settle.return_value = settled

        response = await _call('POST', '/actions', json=BOTH)

        assert response.status_code == status
        letters.settle.assert_awaited_once_with(
            {'one': LetterAction.REPLAY, 'two': LetterAction.DELETE}
        )

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        'body',
        [
            {},
            {'actions': {}},
            {'actions': {'one': 'purge'}},
            {'actions': dict.fromkeys(map(str, range(101)), 'delete')},
        ],
    )
    async def test_refuses_a_choice_it_does_not_know(self, letters, body):
        response = await _call('POST', '/actions', json=body)

        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        letters.settle.assert_not_awaited()


class TestUnavailable:
    @pytest.mark.anyio
    @pytest.mark.parametrize('error', [AMQPConnectionError('down'), ConnectionRefusedError()])
    async def test_says_so_while_the_broker_is_down(self, letters, error):
        letters.preview.side_effect = error
        letters.settle.side_effect = error

        listed = await _call('GET')
        settled = await _call('POST', '/actions', json=BOTH)

        assert listed.status_code == settled.status_code == HTTPStatus.SERVICE_UNAVAILABLE


class TestAccess:
    @pytest.mark.anyio
    async def test_only_the_owner_gets_in(self, letters):
        listed = await _call('GET', cookie='forged')
        settled = await _call('POST', '/actions', cookie='forged', json=BOTH)

        assert listed.status_code == settled.status_code == HTTPStatus.UNAUTHORIZED
        letters.settle.assert_not_awaited()

    @pytest.mark.anyio
    async def test_refuses_a_choice_from_another_origin(self, letters):
        response = await _call('POST', '/actions', origin='https://evil.test', json=BOTH)

        assert response.status_code == HTTPStatus.FORBIDDEN
        letters.settle.assert_not_awaited()
