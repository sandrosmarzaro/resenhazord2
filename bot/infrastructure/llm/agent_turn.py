"""What one turn of the agent keeps between nodes, and how the nodes read it."""

from collections.abc import Awaitable
from dataclasses import asdict, replace
from typing import Any, Protocol, TypedDict, cast

from langchain_core.runnables import RunnableConfig

from bot.domain.models.agent.agent_decision import AgentDecision, AgentOutcome
from bot.domain.models.agent.conversation import Conversation
from bot.domain.models.agent.conversation_status import ConversationStatus
from bot.domain.models.command.command_data import CommandData


class AgentTurnState(TypedDict, total=False, closed=True):
    # Primitives only: the Redis checkpointer will refuse to deserialize custom types.
    conversation: dict[str, Any]
    intent: str
    examples: list[tuple[str, str, float]]
    decision: dict[str, Any]
    result_text: str
    result_jid: str


class Node(Protocol):
    # LangGraph runs a sync node in a thread, so one that starts a task has to be async.
    def __call__(
        self, state: AgentTurnState, config: RunnableConfig
    ) -> dict[str, Any] | Awaitable[dict[str, Any]]: ...


class ReplyNode(Protocol):
    def __call__(self, state: AgentTurnState, config: RunnableConfig) -> dict[str, Any]: ...


def conversation_of(state: AgentTurnState) -> Conversation:
    fields = dict(state.get('conversation') or {})
    status = ConversationStatus(fields.pop('status', ConversationStatus.IDLE))
    return Conversation(status=status, **fields)


def dump(model: Conversation | AgentDecision) -> dict[str, Any]:
    # StrEnum members become plain str so the checkpoint holds primitives only.
    return {
        key: str(value) if isinstance(value, str) else value for key, value in asdict(model).items()
    }


def decision_of(state: AgentTurnState) -> AgentDecision:
    fields = state.get('decision') or {}
    return AgentDecision(
        AgentOutcome(fields['outcome']),
        command=fields.get('command', ''),
        text=fields.get('text', ''),
        provider=fields.get('provider', ''),
        prompt_version=fields.get('prompt_version', ''),
        confidence=fields.get('confidence'),
    )


def data_of(config: RunnableConfig) -> CommandData:
    # data rides the config (ephemeral, never checkpointed); only primitives persist.
    return cast('CommandData', (config.get('configurable') or {})['data'])


def with_context(state: AgentTurnState, config: RunnableConfig) -> CommandData:
    data = data_of(config)
    # Quote wins: a quoted message already carries the bot's question as context.
    question = conversation_of(state).question
    return replace(data, quoted_text=data.quoted_text or question or None)
