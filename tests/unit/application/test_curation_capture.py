import asyncio
from datetime import UTC, date, datetime

import pytest
from sqlalchemy.exc import SQLAlchemyError
from structlog.testing import capture_logs

from bot.application.agent.agent_response import AgentResponseTranslator
from bot.application.agent.curation_capture import CurationCapture
from bot.application.agent.example_selector import ExampleSelector
from bot.application.agent.llm_command_mapper import LLMCommandMapper
from bot.application.conversation.agent_feedback import AgentFeedback
from bot.application.conversation.agent_graph_nodes import AgentGraphNodes
from bot.domain.models.agent.conversation import Conversation
from bot.domain.models.agent.curation_item import CurationSource
from bot.domain.models.agent.llm_response import LLMResponse
from bot.domain.shared.command_registry import CommandRegistry
from bot.infrastructure.agent.curation_store import SqlCurationStore
from bot.infrastructure.llm.graph_orchestrator import GraphAgentOrchestrator
from tests.factories.command_data import GroupCommandDataFactory

UNSURE = {'name': 'placar', 'arguments': '{"now": true, "confidence": 0.3}'}
REQUEST = 'placar pro @5511999998888'


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def store(mocker):
    return mocker.create_autospec(SqlCurationStore, instance=True)


@pytest.fixture
def provider(mocker):
    provider = mocker.Mock()
    provider.complete = mocker.AsyncMock(
        return_value=LLMResponse(content='', provider='groq', model='m', tool_call=UNSURE)
    )
    return provider


def build(store, provider) -> tuple[GraphAgentOrchestrator, CurationCapture]:
    capture = CurationCapture(store, b's' * 32)
    registry = CommandRegistry()
    nodes = AgentGraphNodes(
        ExampleSelector(None),
        LLMCommandMapper(registry, provider),
        AgentResponseTranslator(registry),
        AgentFeedback(registry, capture),
    )
    return GraphAgentOrchestrator(nodes.nodes()), capture


@pytest.fixture
def agent(store, provider):
    orchestrator, capture = build(store, provider)

    async def say(text: str, message_id: str | None = 'one', jid: str = '1@g.us') -> str:
        data = GroupCommandDataFactory(
            text=text, message_id=message_id, jid=jid, sender_jid='5511@s.whatsapp.net'
        )
        reply = await orchestrator.run(data)
        await asyncio.gather(*capture._saving)
        return reply.text

    return say


def kept(store) -> list:
    return [call.args[0] for call in store.add.await_args_list]


class TestLowConfidence:
    @pytest.mark.anyio
    async def test_keeps_what_the_bot_asks_to_confirm(self, agent, store, mocker):
        # 1 a.m. on the 27th in UTC is still the 26th in Brazil.
        clock = mocker.patch('bot.domain.models.agent.curation_item.datetime')
        clock.now.side_effect = datetime(2026, 12, 27, 1, tzinfo=UTC).astimezone

        await agent(REQUEST)

        [item] = kept(store)
        assert (item.source, item.text, item.command, item.confidence, item.day) == (
            CurationSource.LOW_CONFIDENCE,
            'placar pro [pessoa]',
            ',placar now',
            0.3,
            date(2026, 12, 26),
        )

    @pytest.mark.anyio
    async def test_a_redelivery_gets_the_same_id(self, store, provider):
        for _ in range(2):
            # A new process, that lost the conversation.
            orchestrator, capture = build(store, provider)
            data = GroupCommandDataFactory(text=REQUEST, jid='1@g.us', message_id='one')
            await orchestrator.run(data)
            await asyncio.gather(*capture._saving)

        first, second = kept(store)
        assert first.id == second.id

    @pytest.mark.anyio
    @pytest.mark.parametrize('other', [('two', '1@g.us'), ('one', '2@g.us'), (None, '1@g.us')])
    async def test_another_message_gets_another_id(self, agent, store, other):
        await agent(REQUEST)
        await agent(REQUEST, *other)

        first, second = kept(store)
        assert first.id != second.id

    @pytest.mark.anyio
    async def test_skips_a_request_with_nothing_to_learn_from(self, agent, store):
        await agent('@5511999998888')

        store.add.assert_not_awaited()


class TestDenied:
    @pytest.mark.anyio
    @pytest.mark.parametrize('message_id', ['one', None])
    async def test_names_the_proposal_it_answers(self, agent, store, message_id):
        await agent(REQUEST, message_id)

        await agent('não', 'two')

        proposal, denial = kept(store)
        assert denial.id == proposal.id
        assert (denial.source, denial.text, denial.command) == (
            CurationSource.DENIED,
            'placar pro [pessoa]',
            ',placar now',
        )

    @pytest.mark.anyio
    async def test_keeps_a_denial_of_a_proposal_without_an_id(self, store):
        capture = CurationCapture(store, b's' * 32)

        capture.denied(Conversation(request='placar', proposed_command=',placar'))
        await asyncio.gather(*capture._saving)

        [item] = kept(store)
        assert item.text == 'placar'


class TestFailure:
    @pytest.mark.anyio
    @pytest.mark.parametrize('error', [SQLAlchemyError('INSERT placar'), ConnectionRefusedError()])
    async def test_the_reply_goes_out_and_the_log_holds_no_text(self, agent, store, error):
        store.add.side_effect = error

        with capture_logs() as logs:
            reply = await agent('placar')

        assert 'Você quis dizer `,placar now`?' in reply
        [log] = [log for log in logs if log['event'] == 'curation_not_captured']
        assert (log['source'], log['error']) == ('low_confidence', type(error).__name__)

    @pytest.mark.anyio
    async def test_the_reply_does_not_wait_for_the_database(self, store, provider):
        database = asyncio.Event()

        async def hang(_item) -> None:
            await database.wait()

        store.add.side_effect = hang
        orchestrator, capture = build(store, provider)

        reply = await orchestrator.run(GroupCommandDataFactory(text='placar'))

        assert 'Você quis dizer' in reply.text
        database.set()
        await asyncio.gather(*capture._saving)
