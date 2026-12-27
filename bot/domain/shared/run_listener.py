"""How Command.run tells whoever opened the command's trail how the run went."""

from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime

from bot.domain.models.command.config import ParsedCommand


@dataclass(frozen=True)
class FinishedRun:
    command: str
    text: str
    parsed: ParsedCommand
    started_at: datetime
    duration_ms: int
    outcome: str
    failure: BaseException | None


RUN_LISTENER: ContextVar[Callable[[FinishedRun], None] | None] = ContextVar(
    'run_listener', default=None
)
