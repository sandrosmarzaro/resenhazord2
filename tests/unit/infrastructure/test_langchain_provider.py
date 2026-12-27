import json

import httpx
import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from bot.infrastructure.llm.langchain_provider import LangChainProvider, _Model
from bot.ports.agent.llm_provider_port import LLMProviderError

_GROQ_URL = 'https://api.groq.com/openai/v1/chat/completions'
_GOOGLE_URL = 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'
_TOOL = {
    'type': 'function',
    'function': {
        'name': 'placar',
        'description': 'Placar',
        'parameters': {'type': 'object', 'properties': {}},
    },
}


def _completion(content: str) -> httpx.Response:
    choice = {
        'index': 0,
        'finish_reason': 'stop',
        'message': {'role': 'assistant', 'content': content},
    }
    return httpx.Response(200, json={'id': '1', 'model': 'm', 'choices': [choice]})


def _tool_choices(route) -> list[str | None]:
    return [json.loads(call.request.content).get('tool_choice') for call in route.calls]


@pytest.fixture
def provider() -> LangChainProvider:
    return LangChainProvider.from_credentials('groq', 'google')


class TestResponseMapping:
    def test_maps_text_content(self, provider):
        response = provider._to_response(AIMessage(content='use ,menu'))

        assert response.content == 'use ,menu'
        assert response.provider == 'langchain'

    def test_maps_tool_call_with_json_encoded_arguments(self, provider):
        message = AIMessage(
            content='',
            tool_calls=[{'name': 'placar', 'args': {'now': True}, 'id': '1', 'type': 'tool_call'}],
        )

        response = provider._to_response(message)

        assert response.tool_call == {'name': 'placar', 'arguments': '{"now": true}'}

    def test_absent_tool_calls_map_to_none(self, provider):
        response = provider._to_response(AIMessage(content='oi'))

        assert response.tool_call is None

    def test_maps_the_reported_token_usage(self, provider):
        usage = {'input_tokens': 7400, 'output_tokens': 60, 'total_tokens': 7460}

        response = provider._to_response(AIMessage(content='oi', usage_metadata=usage))

        assert response.tokens == 7460

    def test_unreported_usage_maps_to_zero_tokens(self, provider):
        response = provider._to_response(AIMessage(content='oi'))

        assert response.tokens == 0


class TestProviderSelection:
    def test_skips_providers_without_credentials(self):
        provider = LangChainProvider.from_credentials('groq', '')

        assert len(provider._models) == 1

    def test_groq_supports_tools(self):
        provider = LangChainProvider.from_credentials('groq', '')

        assert provider._models[0].supports_tools is True

    def test_google_supports_tools(self):
        provider = LangChainProvider.from_credentials('', 'google')

        assert provider._models[0].supports_tools is True


class TestComplete:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.mark.anyio
    async def test_returns_the_model_reply(self):
        model = GenericFakeChatModel(messages=iter([AIMessage(content=',menu')]))
        provider = LangChainProvider([_Model(model, supports_tools=False)])

        response = await provider.complete('lista de comandos', [])

        assert response.content == ',menu'

    @pytest.mark.anyio
    async def test_no_credentials_raise_provider_error_so_the_agent_reports_unavailable(self):
        provider = LangChainProvider.from_credentials('', '')

        with pytest.raises(LLMProviderError, match='No LLM providers configured'):
            await provider.complete('placar', [])


class TestForcedToolCall:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('url', 'keys'), [(_GROQ_URL, ('groq', '')), (_GOOGLE_URL, ('', 'google'))]
    )
    async def test_every_model_is_asked_for_a_tool_call(self, respx_mock, url, keys):
        route = respx_mock.post(url).mock(return_value=_completion('oi'))

        await LangChainProvider.from_credentials(*keys).complete('placar', [_TOOL])

        assert _tool_choices(route) == ['required']

    @pytest.mark.anyio
    async def test_a_refused_text_answer_is_used_without_another_call(self, respx_mock):
        groq = respx_mock.post(_GROQ_URL).respond(
            400, json={'error': {'code': 'tool_use_failed', 'failed_generation': ',placar'}}
        )

        response = await LangChainProvider.from_credentials('groq', 'google').complete(
            'placar', [_TOOL]
        )

        assert response.content == ',placar'
        assert response.tokens > 0
        assert groq.call_count == 1

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('status', 'body'),
        [
            (401, {}),
            (400, {'error': {'code': 'other'}}),
            (400, ['unexpected']),
            (400, {'error': 'Bad request'}),
            (400, {'error': {'failed_generation': {'reason': 'x'}}}),
        ],
    )
    async def test_another_error_goes_to_the_next_model(self, respx_mock, status, body):
        groq = respx_mock.post(_GROQ_URL).respond(status, json=body)
        respx_mock.post(_GOOGLE_URL).mock(return_value=_completion('oi'))

        response = await LangChainProvider.from_credentials('groq', 'google').complete(
            'placar', [_TOOL]
        )

        assert response.content == 'oi'
        assert groq.call_count == 1
