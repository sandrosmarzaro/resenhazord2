from collections.abc import Awaitable, Callable

from bot.domain.models.people.audit_entry import Change
from bot.domain.models.people.dev import Dev
from bot.ports.storage.dev_list_port import DevCheckPort, DevListPort

# Records the change with what makes it, and keeps the record only if something changed.
type Audited = Callable[[Change, Callable[[], Awaitable[bool]]], Awaitable[bool]]


class DevRoster:
    """The list ,dev keeps in MongoDB, changed from the panel with an audit entry."""

    def __init__(self, devs: DevListPort, check: DevCheckPort, audited: Audited) -> None:
        self._devs = devs
        self._check = check
        self._audited = audited

    async def all(self) -> list[Dev]:
        return [Dev.of(key) for key in await self._devs.list_all()]

    async def add(self, actor: str, ids: list[str]) -> None:
        change = Change(actor, 'dev.add', Dev.of(ids[0]).platform, None, {'ids': ids})
        await self._audited(change, lambda: self._devs.add(ids))

    async def remove(self, actor: str, dev: Dev) -> bool:
        change = Change(actor, 'dev.remove', dev.platform, {'ids': [dev.id]}, None)
        return await self._audited(change, lambda: self._devs.remove([dev.id]))

    async def has_any(self, ids: list[str]) -> bool:
        for one in ids:
            if await self._check.is_dev(one):
                return True
        return False
