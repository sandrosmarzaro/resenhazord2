from typing import Protocol

from bot.domain.models.chats.mention_list import MentionList


class MentionListsPort(Protocol):
    async def of_chat(self, chat_jid: str) -> list[MentionList]: ...

    async def create(self, chat_jid: str, new: MentionList) -> bool:
        """False when the chat already has a list with this name."""
        ...

    async def delete(self, chat_jid: str, name: str) -> bool: ...


class MentionListEditsPort(Protocol):
    async def rename(self, chat_jid: str, old_name: str, new_name: str) -> bool: ...

    async def add(self, chat_jid: str, name: str, jids: list[str]) -> bool: ...

    async def remove(self, chat_jid: str, name: str, jids: list[str]) -> bool: ...


class MentionNicknamesPort(Protocol):
    async def add(self, chat_jid: str, name: str, nickname: str) -> bool:
        """False when no list has this name, or another list or nickname took the new one."""
        ...

    async def remove(self, chat_jid: str, name: str, nickname: str) -> bool: ...
