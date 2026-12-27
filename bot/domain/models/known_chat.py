from dataclasses import dataclass
from datetime import date
from uuid import UUID

from bot.domain.models.command.config import Platform


@dataclass(frozen=True)
class KnownChat:
    """A group the bot is in. On Discord, a channel of a server."""

    id: UUID
    platform: Platform
    native_id: str
    # Empty until the platform says it.
    name: str = ''
    last_seen_on: date | None = None


@dataclass(frozen=True)
class ChatUse:
    chat: KnownChat
    uses: int
