from http import HTTPStatus

import httpx
import pytest
from fakeredis.aioredis import FakeRedis
from redis.exceptions import RedisError

from bot.adapters.http.app import app
from bot.adapters.http.auth.web_chat_access import WebChatAccess
from bot.application.commands.web_chat import WebChat, WebChatBusyError
from bot.application.usage.visit_log import VisitLog
from bot.domain.models.contents.web_answer import AnswerKind, Part, WebAnswer
from bot.domain.models.usage.moment import Origin, VisitOutcome
from bot.infrastructure.access.turnstile import Turnstile
from bot.infrastructure.access.visitor_limit import VisitorLimit
from bot.infrastructure.access.visitor_tokens import VisitorTokens

ORIGIN = 'https://home.test'
TOKENS = VisitorTokens(b's' * 32)
SESSION = '/v1/public/chat/session'
MESSAGES = '/v1/public/chat/messages'


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def chat(mocker):
    chat = mocker.create_autospec(WebChat, instance=True, is_open=True)
    chat.answer.return_value = WebAnswer(
        AnswerKind.REPLY, (Part('17'), Part('', b'png'), Part(audio=b'mp3')), 'd20'
    )
    return chat


@pytest.fixture
def turnstile(mocker):
    return mocker.Mock(Turnstile, site_key='site', passed=mocker.AsyncMock(return_value=True))


@pytest.fixture
def visits(mocker):
    return mocker.create_autospec(VisitLog, instance=True)


@pytest.fixture(autouse=True)
def access(chat, turnstile, visits, monkeypatch):
    limit = VisitorLimit(FakeRedis())
    access = WebChatAccess(chat, turnstile, TOKENS, limit, visits, ORIGIN)
    monkeypatch.setattr(app.state, 'web_chat', access, raising=False)


@pytest.fixture
async def visitor():
    transport = httpx.ASGITransport(app=app)
    headers = {'Origin': ORIGIN, 'Cf-Connecting-Ip': '203.0.113.9'}
    async with httpx.AsyncClient(
        transport=transport, base_url='https://api.test', headers=headers
    ) as client:
        yield client


@pytest.fixture
def admitted(visitor):
    visitor.cookies.set('__Host-visitor', TOKENS.issue())
    return visitor


class TestClosed:
    @pytest.mark.anyio
    async def test_is_not_there_while_its_flag_is_off(self, visitor, chat):
        chat.is_open = False

        assert (await visitor.get('/v1/public/chat')).status_code == HTTPStatus.NOT_FOUND

    @pytest.mark.anyio
    async def test_is_not_there_without_its_settings(self, visitor, monkeypatch):
        monkeypatch.setattr(app.state, 'web_chat', None)

        assert (await visitor.get('/v1/public/chat')).status_code == HTTPStatus.NOT_FOUND


class TestSession:
    @pytest.mark.anyio
    async def test_the_check_opens_the_chat(self, visitor, turnstile):
        assert (await visitor.get('/v1/public/chat')).json() == {'site_key': 'site'}

        response = await visitor.post(SESSION, json={'token': 't'})

        assert response.status_code == HTTPStatus.NO_CONTENT
        turnstile.passed.assert_awaited_once_with('t', '203.0.113.9')
        cookie = response.headers['set-cookie']
        for attribute in ('__Host-visitor=', 'HttpOnly', 'Secure', 'SameSite=strict', 'Path=/'):
            assert attribute in cookie
        assert (await visitor.post(MESSAGES, json={'text': ',d20'})).status_code == HTTPStatus.OK

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('result', 'status'),
        [
            ({'return_value': False}, HTTPStatus.UNAUTHORIZED),
            ({'side_effect': httpx.ConnectError('')}, HTTPStatus.SERVICE_UNAVAILABLE),
        ],
    )
    async def test_stays_closed_without_the_check(self, visitor, turnstile, result, status):
        turnstile.passed.configure_mock(**result)

        response = await visitor.post(SESSION, json={'token': 't'})

        assert response.status_code == status
        assert 'set-cookie' not in response.headers

    @pytest.mark.anyio
    async def test_the_check_can_not_be_tried_forever(self, visitor):
        answers = [await visitor.post(SESSION, json={'token': 't'}) for _ in range(21)]

        assert answers[-1].status_code == HTTPStatus.TOO_MANY_REQUESTS


class TestMessages:
    @pytest.mark.anyio
    async def test_answers(self, admitted, chat):
        response = await admitted.post(MESSAGES, json={'text': ',d20'})

        assert response.json() == {
            'kind': 'reply',
            'parts': [
                {'text': '17', 'image': None, 'audio': None},
                {'text': '', 'image': 'cG5n', 'audio': None},
                {'text': '', 'image': None, 'audio': 'bXAz'},
            ],
        }
        chat.answer.assert_awaited_once_with(',d20', Origin())

    @pytest.mark.anyio
    async def test_asks_for_the_check_first(self, visitor, chat):
        response = await visitor.post(MESSAGES, json={'text': ',d20'})

        assert response.status_code == HTTPStatus.UNAUTHORIZED
        chat.answer.assert_not_awaited()

    @pytest.mark.anyio
    @pytest.mark.parametrize('path', [SESSION, MESSAGES])
    async def test_answers_only_the_home(self, admitted, path):
        response = await admitted.post(
            path, json={'text': ',d20'}, headers={'Origin': 'https://other.test'}
        )

        assert response.status_code == HTTPStatus.FORBIDDEN

    @pytest.mark.anyio
    @pytest.mark.parametrize('text', ['', 'x' * 201])
    async def test_refuses_a_text_out_of_size(self, admitted, text):
        response = await admitted.post(MESSAGES, json={'text': text})

        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    @pytest.mark.anyio
    async def test_says_when_to_come_back(self, admitted, chat):
        answers = [await admitted.post(MESSAGES, json={'text': ',d20'}) for _ in range(11)]

        assert answers[-1].status_code == HTTPStatus.TOO_MANY_REQUESTS
        assert answers[-1].headers['retry-after'] == '600'
        assert chat.answer.await_count == 10

    @pytest.mark.anyio
    async def test_is_busy_with_the_others(self, admitted, chat):
        chat.answer.side_effect = WebChatBusyError

        response = await admitted.post(MESSAGES, json={'text': ',d20'})

        assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE

    @pytest.mark.anyio
    @pytest.mark.parametrize('path', [SESSION, MESSAGES])
    async def test_closes_when_it_can_not_count(self, admitted, mocker, path):
        mocker.patch('bot.infrastructure.access.visitor_limit.count_hit', side_effect=RedisError)
        body = {'token': 't'} if path == SESSION else {'text': ',d20'}

        response = await admitted.post(path, json=body)

        assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE


class TestVisits:
    @pytest.mark.anyio
    async def test_records_what_was_asked_and_how_it_ended(self, admitted, visits):
        await admitted.post(MESSAGES, json={'text': ',d20'})

        visits.record.assert_called_once_with('203.0.113.9', 'd20', VisitOutcome.REPLY)

    @pytest.mark.anyio
    async def test_records_who_went_over_the_limit(self, admitted, visits):
        for _ in range(VisitorLimit.BURST.writes):
            await admitted.post(MESSAGES, json={'text': ',d20'})
        visits.record.reset_mock()

        await admitted.post(MESSAGES, json={'text': ',d20'})

        visits.record.assert_called_once_with('203.0.113.9', '', VisitOutcome.REFUSED)

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('country', 'timezone', 'origin'),
        [
            ('AR', 'America/Buenos_Aires', Origin('AR', 'America/Buenos_Aires')),
            ('XX', '', Origin()),
            ('T1', 'Etc/GMT+3', Origin('', 'Etc/GMT+3')),
        ],
    )
    async def test_says_where_the_visitor_is(self, admitted, chat, country, timezone, origin):
        headers = {'Cf-Ipcountry': country}

        await admitted.post(MESSAGES, json={'text': ',d20', 'timezone': timezone}, headers=headers)

        chat.answer.assert_awaited_once_with(',d20', origin)

    @pytest.mark.anyio
    async def test_a_timezone_can_not_be_anything(self, admitted, chat):
        response = await admitted.post(MESSAGES, json={'text': ',d20', 'timezone': 'a|b'})

        assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
        chat.answer.assert_not_awaited()
