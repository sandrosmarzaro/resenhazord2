from dataclasses import dataclass

from bot.domain.models.chats.chat_config import ChatKey


@dataclass(frozen=True)
class Usage:
    """How many times one chat ran a command in a day."""

    chat: ChatKey
    command: str
    count: int
