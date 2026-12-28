from datetime import UTC, datetime

import pytest
from structlog.testing import capture_logs

from bot.application.agent.llm_command_mapper import LLMCommandMapper
from bot.domain.commands.adult.rule34 import Rule34Command
from bot.domain.commands.football.score import ScoreCommand
from bot.domain.models.agent.agent_decision import AgentDecision, AgentOutcome
from bot.domain.models.agent.llm_response import LLMResponse
from bot.domain.models.agent.retrieved_example import RetrievedExample
from bot.domain.models.agent.system_prompt import SystemPrompt
from bot.domain.models.command.command_data import CommandData
from bot.domain.shared.command_registry import CommandRegistry
from bot.infrastructure.llm.langchain_provider import LangChainProvider
from bot.ports.agent.llm_provider_port import LLMProviderError
from bot.ports.agent.prompt_registry_port import PromptRegistryError
from tests.wiring import wired

_EXAMPLE = RetrievedExample(text='mostrar placar dos jogos', command=',score --now', score=0.9)


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def provider(mocker):
    provider = mocker.Mock()
    provider.complete = mocker.AsyncMock(
        return_value=LLMResponse(content='', provider='groq', model='m')
    )
    return provider


@pytest.fixture
def mapper(provider) -> LLMCommandMapper:
    registry = CommandRegistry()
    registry.register(wired(ScoreCommand))
    return LLMCommandMapper(registry, provider)


def _reply(provider, *, content: str = '', tool_call: dict | None = None) -> None:
    provider.complete.return_value = LLMResponse(
        content=content, provider='groq', model='m', tool_call=tool_call
    )


def _data(text: str, *, quoted_text: str | None = None) -> CommandData:
    return CommandData(
        text=text, jid='test@g.us', sender_jid='test@s.whatsapp.net', quoted_text=quoted_text
    )


def _prompt(provider) -> str:
    return provider.complete.call_args.args[0]


class _FakePromptRegistry:
    def __init__(self, system_prompt: SystemPrompt) -> None:
        self._system_prompt = system_prompt

    def system_prompt(self) -> SystemPrompt:
        return self._system_prompt


class _FakeBudget:
    def __init__(self, refill_at: datetime | None = None) -> None:
        self._refill_at = refill_at
        self.spent: list[int] = []

    async def refill_at(self, data: CommandData) -> datetime | None:
        return self._refill_at

    async def spend(self, data: CommandData, tokens: int) -> None:
        self.spent.append(tokens)


class TestPrompt:
    @pytest.mark.anyio
    async def test_strips_the_bot_mention(self, mapper, provider):
        await mapper.map(_data('@resenhazord ver placar'), [_EXAMPLE])

        assert '@resenhazord' not in _prompt(provider)
        assert 'ver placar' in _prompt(provider)

    @pytest.mark.anyio
    async def test_includes_the_examples(self, mapper, provider):
        await mapper.map(_data('placar'), [_EXAMPLE])

        assert 'Usuário: "mostrar placar dos jogos" -> Comando: ,score --now' in _prompt(provider)

    @pytest.mark.anyio
    async def test_includes_the_quoted_question_as_context(self, mapper, provider):
        await mapper.map(_data('sim', quoted_text='Não sei..., use ,time'), [])

        assert 'Contexto da mensagem anterior: "Não sei..., use ,time"' in _prompt(provider)

    @pytest.mark.anyio
    async def test_omits_the_context_block_without_a_quote(self, mapper, provider):
        await mapper.map(_data('me mande um fato'), [])

        assert 'Contexto da mensagem anterior' not in _prompt(provider)

    @pytest.mark.anyio
    async def test_uses_the_registry_prompt_and_reports_its_version(self, provider):
        injected = SystemPrompt(template='CUSTOM {command_list}', version='abc123')
        mapper = LLMCommandMapper(CommandRegistry(), provider, _FakePromptRegistry(injected))

        decision = await mapper.map(_data('placar'), [])

        assert _prompt(provider).startswith('CUSTOM')
        assert decision.prompt_version == 'abc123'


class TestToolCalls:
    @pytest.mark.anyio
    async def test_command_tool_call_maps_to_the_command(self, mapper, provider):
        _reply(
            provider,
            tool_call={'name': 'placar', 'arguments': '{"now": true, "confidence": 0.9}'},
        )

        decision = await mapper.map(_data('placar agora'), [])

        assert decision == AgentDecision(
            AgentOutcome.COMMAND, command=',placar now', provider='groq'
        )

    @pytest.mark.anyio
    async def test_low_confidence_command_asks_for_confirmation(self, mapper, provider):
        _reply(
            provider,
            tool_call={'name': 'placar', 'arguments': '{"now": true, "confidence": 0.3}'},
        )

        decision = await mapper.map(_data('placar'), [])

        assert decision.outcome == AgentOutcome.CONFIRM
        assert decision.command == ',placar now'
        assert decision.text == 'Você quis dizer `,placar now`?'

    @pytest.mark.anyio
    @pytest.mark.parametrize('arguments', ['{"now": true}', '{"now": true, "confidence": "alta"}'])
    async def test_a_command_without_a_confidence_asks_for_confirmation(
        self, mapper, provider, arguments
    ):
        _reply(provider, tool_call={'name': 'placar', 'arguments': arguments})

        decision = await mapper.map(_data('placar'), [])

        assert decision.outcome == AgentOutcome.CONFIRM

    @pytest.mark.anyio
    async def test_nsfw_commands_are_offered(self, provider):
        registry = CommandRegistry()
        registry.register(wired(Rule34Command))

        await LLMCommandMapper(registry, provider).map(_data('rule 34'), [])

        assert 'rule_34' in {t['function']['name'] for t in provider.complete.call_args.args[1]}

    @pytest.mark.anyio
    async def test_every_command_tool_requires_the_confidence(self, mapper, provider):
        await mapper.map(_data('placar'), [])

        [tool] = [
            t for t in provider.complete.call_args.args[1] if t['function']['name'] == 'placar'
        ]
        parameters = tool['function']['parameters']
        assert parameters['required'] == ['confidence']
        assert parameters['properties']['confidence'] == {'type': 'number'}

    @pytest.mark.anyio
    async def test_clarify_carries_the_question(self, mapper, provider):
        _reply(
            provider,
            tool_call={'name': 'clarify', 'arguments': '{"question": "Qual jogo de cartas?"}'},
        )

        decision = await mapper.map(_data('uma carta'), [])

        assert decision.outcome == AgentOutcome.CLARIFY
        assert decision.text == 'Qual jogo de cartas?'

    @pytest.mark.anyio
    async def test_suggest_carries_the_message(self, mapper, provider):
        _reply(provider, tool_call={'name': 'suggest', 'arguments': '{"message": "Use ,time"}'})

        decision = await mapper.map(_data('fundação do flamengo'), [])

        assert decision.outcome == AgentOutcome.SUGGEST
        assert decision.text == 'Use ,time'

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        'tool_call',
        [
            {'name': 'clarify', 'arguments': '{}'},
            {'name': 'suggest', 'arguments': '{}'},
            {'name': 'clarify', 'arguments': 'not json'},
        ],
    )
    async def test_empty_or_malformed_meta_tool_is_unresolvable(self, mapper, provider, tool_call):
        _reply(provider, tool_call=tool_call)

        decision = await mapper.map(_data('algo'), [])

        assert decision.outcome == AgentOutcome.UNRESOLVABLE
        assert 'menu' in decision.text


class TestPlainContent:
    @pytest.mark.anyio
    @pytest.mark.parametrize('content', [',placar now', '`,placar --now`', '/placar now'])
    async def test_command_text_asks_for_confirmation(self, mapper, provider, content):
        _reply(provider, content=content)

        decision = await mapper.map(_data(',scarra'), [])

        assert decision == AgentDecision(
            AgentOutcome.CONFIRM,
            command=',placar now',
            text='Você quis dizer `,placar now`?',
            provider='groq',
        )

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('content', 'outcome'),
        [
            ('{"name": "placar", "arguments": {"confidence": 0.9}}', AgentOutcome.COMMAND),
            ('{"name": "placar", "arguments": {}}', AgentOutcome.CONFIRM),
            ('placar(confidence=0.9)', AgentOutcome.COMMAND),
            ('suggest(message="Use ,placar", command=",placar")', AgentOutcome.SUGGEST),
        ],
    )
    async def test_a_tool_call_written_as_text_is_read_as_one(
        self, mapper, provider, content, outcome
    ):
        _reply(provider, content=content)

        decision = await mapper.map(_data('placar'), [])

        assert decision.outcome == outcome

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        'content',
        ['random gibberish that matches nothing', ',naoexiste', '{"name": "naoexiste"}', ''],
    )
    async def test_anything_else_is_unresolvable(self, mapper, provider, content):
        _reply(provider, content=content)

        decision = await mapper.map(_data('blah'), [])

        assert decision.outcome == AgentOutcome.UNRESOLVABLE


class TestAnswerLog:
    @pytest.mark.anyio
    async def test_tells_which_model_answered_and_what_it_cost(self, mapper, provider):
        provider.complete.return_value = LLMResponse(
            content=',menu', provider='langchain', model='gpt-oss-120b', tokens=5133
        )

        with capture_logs() as logs:
            await mapper.map(_data('me ajuda'), [])

        answered = next(log for log in logs if log['event'] == 'agent_answered')
        assert (answered['model'], answered['tokens']) == ('gpt-oss-120b', 5133)
        assert answered['seconds'] >= 0


class TestProviderFailure:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        'error',
        [
            LLMProviderError('No LLM providers configured'),
            PromptRegistryError('hub down'),
        ],
    )
    async def test_failure_is_unavailable(self, mapper, provider, error):
        provider.complete.side_effect = error

        decision = await mapper.map(_data('placar'), [])

        assert decision.outcome == AgentOutcome.UNAVAILABLE
        assert 'IA indisponível' in decision.text

    @pytest.mark.anyio
    async def test_failure_alerts_sentry(self, mapper, provider, mocker):
        capture = mocker.patch(
            'bot.application.agent.llm_command_mapper.sentry_sdk.capture_message'
        )
        provider.complete.side_effect = LLMProviderError('rate limited')

        await mapper.map(_data('placar'), [])

        capture.assert_called_once_with('agent_unavailable', level='error')

    @pytest.mark.anyio
    async def test_every_model_failing_is_unavailable(self, respx_mock):
        respx_mock.post('https://api.groq.com/openai/v1/chat/completions').respond(401)
        respx_mock.post(
            'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'
        ).respond(401)
        provider = LangChainProvider.from_credentials('groq', 'google')
        mapper = LLMCommandMapper(CommandRegistry(), provider)

        decision = await mapper.map(_data('placar'), [])

        assert decision.outcome == AgentOutcome.UNAVAILABLE


class TestTokenBudget:
    @pytest.mark.anyio
    async def test_an_exhausted_budget_says_when_it_refills(self, provider):
        budget = _FakeBudget(refill_at=datetime(2026, 10, 29, 14, 32, tzinfo=UTC))
        mapper = LLMCommandMapper(CommandRegistry(), provider, budget=budget)

        decision = await mapper.map(_data('placar'), [])

        assert decision == AgentDecision(
            AgentOutcome.OVER_BUDGET,
            text=LLMCommandMapper.OVER_BUDGET_MSG.format(refill='14:32'),
        )
        provider.complete.assert_not_awaited()

    @pytest.mark.anyio
    async def test_a_call_is_debited_its_reported_usage(self, provider):
        budget = _FakeBudget()
        provider.complete.return_value = LLMResponse(
            content=',menu', provider='groq', model='m', tokens=7460
        )
        mapper = LLMCommandMapper(CommandRegistry(), provider, budget=budget)

        await mapper.map(_data('menu'), [])

        assert budget.spent == [7460]

    @pytest.mark.anyio
    async def test_a_failed_call_is_not_debited(self, provider):
        budget = _FakeBudget()
        provider.complete.side_effect = LLMProviderError('timeout')
        mapper = LLMCommandMapper(CommandRegistry(), provider, budget=budget)

        await mapper.map(_data('placar'), [])

        assert budget.spent == []
