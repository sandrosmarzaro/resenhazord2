import json

import httpx
import pytest

from bot.domain.services.game.opgg_client import OpggClient, OpggMcpError
from tests.wiring import wired

MCP_URL = 'https://mcp-api.op.gg/mcp'

CUSTOM_FORMAT = """class Champion: summary, runes
class Summary: id, roles
class Runes: id, win
Champion(Summary(1, ['mid']), Runes(8112, 0.52))"""


def _answer(request: httpx.Request) -> httpx.Response:
    if json.loads(request.content)['method'] == 'initialize':
        return httpx.Response(200, json={'result': {'protocolVersion': '1.0.0'}})
    content = [{'type': 'text', 'text': CUSTOM_FORMAT}]
    return httpx.Response(200, json={'result': {'content': content}})


class TestCustomFormat:
    @pytest.mark.anyio
    async def test_parses_nested_classes_into_named_fields(self, respx_mock):
        respx_mock.post(MCP_URL).mock(side_effect=_answer)

        analysis = await wired(OpggClient, opgg_mcp_url=MCP_URL).get_champion_analysis('Ahri')

        assert analysis == {
            'champion': {
                'summary': {'id': 1, 'roles': ['mid']},
                'runes': {'id': 8112, 'win': 0.52},
            }
        }


def _answers(result: dict) -> list[httpx.Response]:
    started = httpx.Response(200, json={'result': {'protocolVersion': '1.0.0'}})
    return [started, httpx.Response(200, json=result)]


@pytest.fixture
def client():
    return wired(OpggClient, opgg_mcp_url=MCP_URL)


class TestAnalysis:
    @pytest.mark.anyio
    async def test_reads_json_past_what_is_not_text(self, client, respx_mock):
        content = [{'type': 'image'}, {'type': 'text', 'text': '{"id": 1}'}]
        respx_mock.post(MCP_URL).mock(side_effect=_answers({'result': {'content': content}}))

        assert await client.get_champion_analysis('Ahri') == {'id': 1}

    @pytest.mark.anyio
    async def test_starts_the_session_once(self, client, respx_mock):
        route = respx_mock.post(MCP_URL).mock(side_effect=_answer)

        await client.get_champion_analysis('Ahri')
        await client.get_champion_analysis("Kai'Sa")

        methods = [json.loads(call.request.content)['method'] for call in route.calls]
        assert methods == ['initialize', 'tools/call', 'tools/call']


class TestErrors:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('answer', 'message'),
        [
            ({'error': 'busy'}, 'Tool call failed'),
            ({'result': {}}, 'Empty response'),
            ({'result': {'isError': False}}, 'No parseable content'),
            (
                {'result': {'isError': True, 'content': [{'type': 'text', 'text': '{}'}]}},
                'Tool call failed',
            ),
            ({'result': {'content': [{'type': 'image'}]}}, 'No parseable content'),
        ],
    )
    async def test_says_what_was_wrong_with_the_answer(self, client, respx_mock, answer, message):
        respx_mock.post(MCP_URL).mock(side_effect=_answers(answer))

        with pytest.raises(OpggMcpError, match=message):
            await client.get_champion_analysis('Ahri')

    @pytest.mark.anyio
    async def test_a_refused_session_is_an_error(self, client, respx_mock):
        respx_mock.post(MCP_URL).respond(json={'error': 'busy'})

        with pytest.raises(OpggMcpError, match='Initialize failed'):
            await client.get_champion_analysis('Ahri')

    @pytest.mark.anyio
    async def test_a_dead_server_is_an_error(self, client, respx_mock):
        respx_mock.post(MCP_URL).mock(side_effect=httpx.ConnectError('down'))

        with pytest.raises(OpggMcpError, match='Failed to fetch analysis for Ahri'):
            await client.get_champion_analysis('Ahri')
