from collections.abc import Iterable
from typing import Protocol

from bot.domain.models.command.config import Platform


class SubscribersPort(Protocol):
    async def add(self, platform: Platform, person: str, address: str) -> None: ...

    async def remove(self, platform: Platform, person: Iterable[str]) -> bool: ...
