from dataclasses import dataclass

from bot.infrastructure.execution_store import ExecutionStore
from bot.ports.agent_orchestrator_port import AgentOrchestratorPort


@dataclass(frozen=True)
class BotCore:
    """The services every platform shares, built once by register_all_commands."""

    agent: AgentOrchestratorPort
    executions: ExecutionStore
