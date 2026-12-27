from datetime import date
from typing import Protocol

from bot.domain.models.chats.birthday import Birthday


class BirthdayBookPort(Protocol):
    async def register(self, chat_jid: str, birthdays: list[Birthday]) -> None: ...

    async def remove(self, chat_jid: str, user_jids: list[str]) -> int: ...

    async def save_message(self, chat_jid: str, text: str) -> None: ...


class BirthdayCalendarPort(Protocol):
    async def of_chat(self, chat_jid: str) -> list[Birthday]: ...

    async def on(self, today: date) -> dict[str, list[str]]: ...

    async def message_for(self, chat_jid: str) -> str | None: ...
