"""Wires the agent that maps free text to commands."""

from bot.application.agent.agent_response import AgentResponseTranslator
from bot.application.agent.curation_capture import CurationCapture
from bot.application.agent.example_selector import ExampleSelector
from bot.application.agent.llm_command_mapper import LLMCommandMapper
from bot.application.conversation.agent_feedback import AgentFeedback
from bot.application.conversation.agent_graph_nodes import AgentGraphNodes
from bot.domain.shared.command_registry import CommandRegistry
from bot.infrastructure.agent.curation_store import SqlCurationInbox
from bot.infrastructure.agent.token_budget import TokenBudget, TokenBudgetPolicy
from bot.infrastructure.llm.graph_orchestrator import GraphAgentOrchestrator
from bot.infrastructure.llm.langchain_provider import LangChainProvider
from bot.infrastructure.llm.langsmith_prompt_registry import LangSmithPromptRegistry
from bot.infrastructure.llm.upstash_retriever import UpstashExampleRetriever
from bot.settings import Settings


def build_agent_graph(
    registry: CommandRegistry,
    settings: Settings,
    redis_url: str | None,
    capture: CurationCapture | None = None,
) -> GraphAgentOrchestrator:
    # redis_url present -> durable Redis checkpointer; absent -> in-memory MemorySaver.
    provider = LangChainProvider.from_credentials(
        settings.groq_api_key, settings.google_ai_studio_token
    )
    prompt_registry = None
    if settings.langsmith_api_key:
        prompt_registry = LangSmithPromptRegistry.from_credentials(
            settings.langsmith_api_key,
            settings.langsmith_prompt_name,
            settings.langsmith_prompt_tag,
        )
    budget = TokenBudget.from_url(redis_url, _budget_policy(settings)) if redis_url else None
    nodes = AgentGraphNodes(
        ExampleSelector(example_index(settings)),
        LLMCommandMapper(registry, provider, prompt_registry, budget),
        AgentResponseTranslator(registry),
        AgentFeedback(registry, capture),
    )
    return GraphAgentOrchestrator(nodes.nodes(), redis_url)


def example_index(settings: Settings) -> UpstashExampleRetriever | None:
    if not settings.upstash_vector_rest_url:
        return None
    return UpstashExampleRetriever.from_credentials(
        settings.upstash_vector_rest_url, settings.upstash_vector_rest_token
    )


def curation_capture(settings: Settings) -> CurationCapture | None:
    # Only the owner's screen reads what it keeps.
    if not settings.owner_ready:
        return None
    return CurationCapture(SqlCurationInbox(), settings.jwt_secret.encode())


def _budget_policy(settings: Settings) -> TokenBudgetPolicy:
    owners = frozenset(jid.strip() for jid in settings.owner_jids.split(',') if jid.strip())
    return TokenBudgetPolicy(
        settings.agent_tokens_per_day_user,
        settings.agent_tokens_per_day_group,
        enforce=settings.agent_budget_enforce,
        owners=owners,
    )
