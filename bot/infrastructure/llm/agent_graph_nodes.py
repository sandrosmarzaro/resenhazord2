import time
from dataclasses import dataclass, replace
from typing import Any, ClassVar

import structlog
from langchain_core.runnables import RunnableConfig

from bot.application.agent.agent_response import AgentResponseTranslator
from bot.application.agent.example_selector import ExampleSelector
from bot.application.agent.llm_command_mapper import LLMCommandMapper
from bot.data.agent.agent_replies import ASK_AGAIN_QUESTION
from bot.domain.constants import CLARIFY_PREFIX, SUGGEST_PREFIX
from bot.domain.models.agent.agent_decision import AgentDecision, AgentOutcome
from bot.domain.models.agent.conversation import Conversation
from bot.domain.models.agent.retrieved_example import RetrievedExample
from bot.domain.models.command.command_data import CommandData
from bot.infrastructure.llm.agent_feedback import AgentFeedback
from bot.infrastructure.llm.agent_turn import (
    AgentTurnState,
    Node,
    ReplyNode,
    conversation_of,
    data_of,
    decision_of,
    dump,
    with_context,
)
from bot.infrastructure.observability.metrics import record_agent_mapping

logger = structlog.get_logger()


@dataclass(frozen=True)
class _ReplySpec:
    prefix: str
    keeps_waiting: bool
    fixed: AgentDecision | None = None


class AgentGraphNodes:
    """LangGraph glue: each node loads the turn, delegates, and stores primitives back.
    The conversation rules live in Conversation; the edges in GraphAgentOrchestrator."""

    # A reply that keeps waiting stores its text as the pending question, plus the
    # decision's command when there is one (that makes it a yes/no confirmation).
    _REPLIES: ClassVar[frozendict[str, _ReplySpec]] = frozendict(
        {
            'ask': _ReplySpec(CLARIFY_PREFIX, keeps_waiting=True),
            'menu_hint': _ReplySpec(
                CLARIFY_PREFIX,
                keeps_waiting=False,
                fixed=AgentDecision(AgentOutcome.MENU_HINT, text=LLMCommandMapper.UNRESOLVABLE_MSG),
            ),
            'suggest': _ReplySpec(SUGGEST_PREFIX, keeps_waiting=False),
            'fallback': _ReplySpec(CLARIFY_PREFIX, keeps_waiting=False),
        }
    )
    _PROPOSAL: ClassVar[_ReplySpec] = _ReplySpec(CLARIFY_PREFIX, keeps_waiting=True)
    _DENIAL: ClassVar[_ReplySpec] = _ReplySpec(
        CLARIFY_PREFIX,
        keeps_waiting=True,
        fixed=AgentDecision(AgentOutcome.DENIED, text=ASK_AGAIN_QUESTION),
    )

    def __init__(
        self,
        selector: ExampleSelector,
        mapper: LLMCommandMapper,
        translator: AgentResponseTranslator,
        feedback: AgentFeedback,
    ) -> None:
        self._selector = selector
        self._mapper = mapper
        self._translator = translator
        self._feedback = feedback
        self._propose = self._reply_node(self._PROPOSAL)
        self._ask_again = self._reply_node(self._DENIAL)

    def nodes(self) -> dict[str, Node]:
        replies: dict[str, Node] = {
            name: self._reply_node(spec) for name, spec in self._REPLIES.items()
        }
        return {
            'route_input': self._route_input,
            'retrieve_examples': self._retrieve_examples,
            'call_llm': self._call_llm,
            'execute': self._execute,
            'execute_proposed': self._execute_proposed,
            'confirm': self._confirm,
            'ask_again': self._deny,
            **replies,
        }

    def _route_input(self, state: AgentTurnState, config: RunnableConfig) -> dict[str, Any]:
        conversation = conversation_of(state).resumed(time.time())
        return {
            'conversation': dump(conversation),
            'intent': str(conversation.intent(data_of(config).text)),
        }

    async def _retrieve_examples(
        self, state: AgentTurnState, config: RunnableConfig
    ) -> dict[str, Any]:
        data = with_context(state, config)
        examples = await self._selector.select(data.text)
        rows = [(example.text, example.command, example.score) for example in examples]
        direct = self._selector.direct_match(data, examples)
        if direct is None:
            return {'examples': rows, 'decision': {}}
        logger.info('agent_direct_match', example=direct.text, score=direct.score)
        decision = AgentDecision(AgentOutcome.DIRECT, command=direct.command)
        return {'examples': rows, 'decision': dump(decision)}

    async def _call_llm(self, state: AgentTurnState, config: RunnableConfig) -> dict[str, Any]:
        examples = [RetrievedExample(*row) for row in state.get('examples', [])]
        decision = await self._mapper.map(with_context(state, config), examples)
        return {'decision': dump(decision)}

    def _execute(self, state: AgentTurnState, config: RunnableConfig) -> dict[str, Any]:
        decision = decision_of(state)
        self._feedback.executed(state.get('examples', []), decision.outcome, decision.command)
        return self._finish(decision, self._run(config, decision.command), Conversation())

    def _execute_proposed(self, state: AgentTurnState, config: RunnableConfig) -> dict[str, Any]:
        command = conversation_of(state).proposed_command
        self._feedback.executed(state.get('examples', []), AgentOutcome.CONFIRMED, command)
        result = self._run(config, command)
        return self._finish(AgentDecision(AgentOutcome.CONFIRMED), result, Conversation())

    # Async with nothing to await: LangGraph runs a plain node in a thread, where the capture
    # couldn't start its background save.
    async def _confirm(self, state: AgentTurnState, config: RunnableConfig) -> dict[str, Any]:
        curation_id = self._feedback.proposed(data_of(config), decision_of(state))
        turn = self._propose(state, config)
        turn['conversation']['curation_id'] = curation_id
        return turn

    async def _deny(self, state: AgentTurnState, config: RunnableConfig) -> dict[str, Any]:
        self._feedback.denied(conversation_of(state), data_of(config).text)
        return self._ask_again(state, config)

    def _reply_node(self, spec: _ReplySpec) -> ReplyNode:
        def reply(state: AgentTurnState, config: RunnableConfig) -> dict[str, Any]:
            decision = spec.fixed or decision_of(state)
            conversation = Conversation()
            if spec.keeps_waiting:
                conversation = conversation_of(state).awaiting(
                    decision.text,
                    time.time(),
                    proposed_command=decision.command,
                    request=data_of(config).text,
                )
            result = replace(data_of(config), text=f'{spec.prefix}{decision.text}')
            return self._finish(decision, result, conversation)

        return reply

    def _run(self, config: RunnableConfig, command: str) -> CommandData:
        return self._translator.translate(data_of(config), command.lstrip(','), '')

    def _finish(
        self, decision: AgentDecision, result: CommandData, conversation: Conversation
    ) -> dict[str, Any]:
        record_agent_mapping(decision.outcome, decision.provider, decision.prompt_version)
        return {
            'result_text': result.text,
            'result_jid': result.jid,
            'conversation': dump(conversation),
        }
