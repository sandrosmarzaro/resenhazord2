from collections.abc import Awaitable, Callable
from datetime import date
from typing import Protocol
from uuid import UUID

from bot.domain.models.agent.curation_item import CurationItem


class CurationInboxPort(Protocol):
    async def add(self, item: CurationItem) -> None: ...

    async def pending(self) -> list[CurationItem]: ...

    async def expire(self, before: date) -> None: ...


class CurationVerdictsPort(Protocol):
    async def approve(
        self, item_id: UUID, publish: Callable[[CurationItem], Awaitable[str]]
    ) -> bool: ...

    async def reject(self, item_id: UUID) -> bool: ...
