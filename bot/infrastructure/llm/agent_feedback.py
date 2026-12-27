from collections.abc import Iterable

import structlog

from bot.application.agent.curation_capture import CurationCapture
from bot.domain.commands.base import Command
from bot.domain.models.agent.agent_decision import AgentDecision, AgentOutcome
from bot.domain.models.agent.conversation import Conversation
from bot.domain.models.command.command_data import CommandData
from bot.domain.shared.command_registry import CommandRegistry
from bot.infrastructure.observability.metrics import record_agent_retrieval

logger = structlog.get_logger()


class AgentFeedback:
    """What users' answers say about the agent: the denials to learn from, and the
    retrieval recall@k over the commands they actually ran."""

    def __init__(self, registry: CommandRegistry, capture: CurationCapture | None = None) -> None:
        self._registry = registry
        self._capture = capture

    def proposed(self, data: CommandData, decision: AgentDecision) -> str:
        return self._capture.proposed(data, decision) if self._capture else ''

    def denied(self, conversation: Conversation, reply: str) -> None:
        # One event holding the wrong mapping and its context: the raw material for
        # new retrieval examples and eval cases.
        logger.info(
            'agent_denied',
            request=conversation.request,
            proposed=conversation.proposed_command,
            reply=reply,
        )
        if self._capture:
            self._capture.denied(conversation)

    def executed(
        self, examples: list[tuple[str, str, float]], outcome: AgentOutcome, command: str
    ) -> None:
        # A direct match is the top example by definition, and the static fallback
        # (score 0) was never retrieved: neither says anything about recall.
        if outcome == AgentOutcome.DIRECT or any(score == 0 for *_, score in examples):
            return
        hit = self.recalls([example_command for _, example_command, _ in examples], command)
        record_agent_retrieval(outcome, hit=hit)

    def recalls(self, example_commands: Iterable[str], command: str) -> bool:
        # Examples spell commands as users do (',score' for ',placar', ',pokemon' for
        # ',pokémon'), so both sides resolve through the same routing the bot uses.
        target = self._resolve(command)
        return target is not None and any(
            self._resolve(example) is target for example in example_commands
        )

    def _resolve(self, command: str) -> Command | None:
        return self._registry.get_strategy(command)
