from typing import Protocol

from bot.domain.models.agent.curation_item import CurationItem


class CurationInboxPort(Protocol):
    async def add(self, item: CurationItem) -> None: ...
