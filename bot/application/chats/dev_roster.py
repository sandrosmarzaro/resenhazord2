from bot.domain.models.people.audit_entry import Change
from bot.domain.models.people.dev import Dev
from bot.infrastructure.database.audit_store import SqlAuditStore
from bot.infrastructure.database.database import Database
from bot.infrastructure.mongo.dev_list_store import MongoDevList


class DevRoster:
    """The list ,dev keeps in MongoDB, changed from the panel with an audit entry.

    The two databases share no transaction. The entry is written first and committed last,
    so an audit that can't be written stops the change.
    """

    def __init__(self) -> None:
        self._devs = MongoDevList()

    async def all(self) -> list[Dev]:
        return [Dev.of(key) for key in await self._devs.list_all()]

    async def add(self, actor: str, ids: list[str]) -> None:
        platform = Dev.of(ids[0]).platform
        async with Database.session() as session:
            change = Change(actor, 'dev.add', platform, None, {'ids': ids})
            await SqlAuditStore.record(session, change)
            if await self._devs.add(ids):
                await session.commit()

    async def remove(self, actor: str, dev: Dev) -> bool:
        async with Database.session() as session:
            change = Change(actor, 'dev.remove', dev.platform, {'ids': [dev.id]}, None)
            await SqlAuditStore.record(session, change)
            removed = await self._devs.remove([dev.id])
            if removed:
                await session.commit()
            return removed

    async def has_any(self, ids: list[str]) -> bool:
        for one in ids:
            if await self._devs.is_dev(one):
                return True
        return False
