from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Protocol


class TelegramKind(StrEnum):
    TEXT = 'text'
    PHOTO = 'photo'
    VIDEO = 'video'
    AUDIO = 'audio'
    VOICE = 'voice'
    DOCUMENT = 'document'
    STICKER = 'sticker'
    ANIMATION = 'animation'


@dataclass(frozen=True)
class TelegramOutbound:
    kind: TelegramKind
    chat_id: int
    text: str | None = None
    buffer: bytes | None = None
    url: str | None = None
    filename: str | None = None
    # A video in the reply spool, uploaded from disk and removed with the upload (#462).
    path: Path | None = None


class TelegramMembersPort(Protocol):
    async def is_admin(self, chat_id: int, user_id: int) -> bool: ...


class TelegramPort(Protocol):
    @property
    def members(self) -> TelegramMembersPort: ...

    async def send(self, outbound: TelegramOutbound) -> str: ...

    async def send_typing(self, chat_id: int) -> None: ...

    async def react(self, chat_id: int, message_id: int, emoji: str) -> None: ...
