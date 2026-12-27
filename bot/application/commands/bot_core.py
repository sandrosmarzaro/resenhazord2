from dataclasses import dataclass

from bot.application.chats.chat_settings import ChatSettings
from bot.application.chats.config_service import ConfigService
from bot.application.chats.group_names import GroupNames
from bot.application.chats.live_roles import LiveRoles
from bot.domain.shared.command_registry import CommandRegistry
from bot.infrastructure.bug_report.execution_store import ExecutionStore
from bot.ports.agent.agent_orchestrator_port import AgentOrchestratorPort


@dataclass(frozen=True)
class BotCore:
    """The services every platform shares, built once by register_all_commands."""

    agent: AgentOrchestratorPort
    executions: ExecutionStore
    config: ConfigService
    registry: CommandRegistry
    roles: LiveRoles
    chat_settings: ChatSettings
    group_names: GroupNames
