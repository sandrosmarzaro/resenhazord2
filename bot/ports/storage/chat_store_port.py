from typing import Protocol

from bot.domain.models.chats.known_chat import KnownChat
from bot.domain.models.command.config import Platform


class ChatStorePort(Protocol):
    async def names(self, platform: str) -> dict[str, str]: ...

    async def replace(self, platform: Platform, names: dict[str, str]) -> None: ...

    async def leave(self, actor: str, chat: KnownChat) -> None: ...
