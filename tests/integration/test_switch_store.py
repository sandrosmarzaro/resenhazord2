from dataclasses import asdict

import pytest
from sqlalchemy import select, text

from bot.domain.commands.base import Platform
from bot.domain.models.switches import Flag, Maintenance, Switches
from bot.infrastructure.database import Database
from bot.infrastructure.models import Base
from bot.infrastructure.switch_store import SqlSwitchStore
from bot.infrastructure.switch_tables import AuditEntryRow

OFF = Flag('short', enabled=False, reason='YouTube fora do ar.')
ON = Flag('short', enabled=True, reason='YouTube fora do ar.')
ON_DISCORD = Flag('short', enabled=False, platform=Platform.DISCORD)


@pytest.fixture
async def store(postgres_url):
    Database.reset()
    Database.configure(postgres_url)
    async with Database.engine().begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.execute(text('TRUNCATE flag, maintenance, audit_entry'))
    yield SqlSwitchStore()
    await Database.close()


async def audit() -> list[tuple]:
    async with Database.session() as session:
        rows = await session.scalars(select(AuditEntryRow).order_by(AuditEntryRow.id))
        return [(row.actor, row.action, row.target, row.before, row.after) for row in rows]


class TestFlags:
    @pytest.mark.anyio
    async def test_the_same_flag_is_replaced_and_both_changes_recorded(self, store):
        await store.set_flag('owner', OFF)
        await store.set_flag('owner', ON)

        assert await store.load() == Switches((ON,))
        assert await audit() == [
            ('owner', 'flag.set', 'short:all', None, asdict(OFF)),
            ('owner', 'flag.set', 'short:all', asdict(OFF), asdict(ON)),
        ]

    @pytest.mark.anyio
    async def test_each_platform_has_its_own(self, store):
        await store.set_flag('owner', OFF)
        await store.set_flag('owner', ON_DISCORD)

        assert await store.clear_flag('owner', 'short', Platform.ALL) is True

        assert await store.load() == Switches((ON_DISCORD,))
        assert (await audit())[-1] == ('owner', 'flag.clear', 'short:all', asdict(OFF), None)

    @pytest.mark.anyio
    async def test_clearing_nothing_records_nothing(self, store):
        assert await store.clear_flag('owner', 'short', Platform.ALL) is False
        assert await audit() == []


class TestMaintenance:
    @pytest.mark.anyio
    async def test_starts_off(self, store):
        assert await store.load() == Switches()

    @pytest.mark.anyio
    async def test_the_last_one_stays_and_both_are_recorded(self, store):
        on = Maintenance(enabled=True, message='Já volto.')
        off = Maintenance(message='Já volto.')
        await store.set_maintenance('owner', on)
        await store.set_maintenance('owner', off)

        assert await store.load() == Switches(maintenance=off)
        assert await audit() == [
            ('owner', 'maintenance.set', 'maintenance', asdict(Maintenance()), asdict(on)),
            ('owner', 'maintenance.set', 'maintenance', asdict(on), asdict(off)),
        ]
