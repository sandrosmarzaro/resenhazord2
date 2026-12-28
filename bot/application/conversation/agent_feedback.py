import structlog

from bot.application.agent.curation_capture import CurationCapture
from bot.application.conversation.agent_metrics import record_agent_retrieval
from bot.application.conversation.recall import recalls
from bot.domain.models.agent.agent_decision import AgentDecision, AgentOutcome
from bot.domain.models.agent.conversation import Conversation
from bot.domain.models.command.command_data import CommandData
from bot.domain.shared.command_registry import CommandRegistry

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
        # Neither the direct match nor the static fallback says anything about recall.
        if outcome == AgentOutcome.DIRECT or any(score == 0 for *_, score in examples):
            return
        hit = recalls(self._registry, [example for _, example, _ in examples], command)
        record_agent_retrieval(outcome, hit=hit)
