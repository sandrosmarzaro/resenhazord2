from dataclasses import asdict, astuple, replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import text

from bot.domain.models.chats.switches import Flag, Maintenance, Switches
from bot.domain.models.command.config import Platform
from bot.domain.models.people.global_block import BlockKind, GlobalBlock
from bot.infrastructure.database.audit_store import SqlAuditStore
from bot.infrastructure.database.block_store import SqlBlockStore
from bot.infrastructure.database.database import Database
from bot.infrastructure.database.flag_store import SqlFlagStore
from bot.infrastructure.database.models import Base
from bot.infrastructure.database.switch_store import SqlSwitchStore
from bot.infrastructure.database.switch_tables import AuditEntryRow

OFF = Flag('short', enabled=False, reason='YouTube fora do ar.')
ON = Flag('short', enabled=True, reason='YouTube fora do ar.')
ON_DISCORD = Flag('short', enabled=False, platform=Platform.DISCORD)
SPAMMER = GlobalBlock(UUID(int=1), Platform.WHATSAPP, BlockKind.PERSON, 'a', 'b')


@pytest.fixture
async def store(postgres_url):
    Database.reset()
    Database.configure(postgres_url)
    async with Database.engine().begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.execute(text('TRUNCATE flag, maintenance, global_block, audit_entry'))
    yield SqlSwitchStore()
    await Database.close()


async def audit() -> list[tuple]:
    return [astuple(entry.change) for entry in reversed(await SqlAuditStore().latest())]


class TestFlags:
    @pytest.mark.anyio
    async def test_the_same_flag_is_replaced_and_both_changes_recorded(self, store):
        await SqlFlagStore().set('owner', OFF)
        await SqlFlagStore().set('owner', ON)

        assert await store.load() == Switches((ON,))
        assert await audit() == [
            ('owner', 'flag.set', 'short:all', None, asdict(OFF)),
            ('owner', 'flag.set', 'short:all', asdict(OFF), asdict(ON)),
        ]

    @pytest.mark.anyio
    async def test_each_platform_has_its_own(self, store):
        await SqlFlagStore().set('owner', OFF)
        await SqlFlagStore().set('owner', ON_DISCORD)

        assert await SqlFlagStore().clear('owner', 'short', Platform.ALL) is True

        assert await store.load() == Switches((ON_DISCORD,))
        assert (await audit())[-1] == ('owner', 'flag.clear', 'short:all', asdict(OFF), None)

    @pytest.mark.anyio
    async def test_clearing_nothing_records_nothing(self, store):
        assert await SqlFlagStore().clear('owner', 'short', Platform.ALL) is False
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


class TestBlocks:
    @pytest.mark.anyio
    async def test_a_person_is_blocked_once_and_recorded(self, store):
        again = replace(SPAMMER, id=UUID(int=2))

        assert await SqlBlockStore().add('owner', SPAMMER) is True
        assert await SqlBlockStore().add('owner', again) is False

        assert (await store.load()).blocks == (SPAMMER,)
        assert await audit() == [
            ('owner', 'block.add', 'whatsapp:person', None, {'native_id': 'a', 'alt_id': 'b'})
        ]

    @pytest.mark.anyio
    async def test_blocking_again_adds_the_id_missing_at_first(self, store):
        partial = replace(SPAMMER, alt_id=None)
        await SqlBlockStore().add('owner', partial)

        assert await SqlBlockStore().add('owner', partial) is False
        assert await SqlBlockStore().add('owner', replace(SPAMMER, id=UUID(int=2))) is True

        assert (await store.load()).blocks == (SPAMMER,)
        assert [(before, after) for *_, before, after in await audit()] == [
            (None, {'native_id': 'a', 'alt_id': None}),
            ({'native_id': 'a', 'alt_id': None}, {'native_id': 'a', 'alt_id': 'b'}),
        ]

    @pytest.mark.anyio
    async def test_a_block_is_lifted_and_recorded(self, store):
        await SqlBlockStore().add('owner', SPAMMER)

        assert await SqlBlockStore().remove('owner', SPAMMER.id) is True
        assert await SqlBlockStore().remove('owner', SPAMMER.id) is False

        assert await store.load() == Switches()
        assert [action for _, action, *_ in await audit()] == ['block.add', 'block.remove']


class TestAudit:
    @pytest.mark.anyio
    async def test_an_entry_lasts_a_year(self, store):
        now = datetime.now(UTC)
        async with Database.session() as session:
            session.add_all(
                AuditEntryRow(
                    actor='owner', action=age, target='', before=None, after=None, created_at=at
                )
                for age, at in (
                    ('past', now - SqlAuditStore.RETENTION - timedelta(days=1)),
                    ('kept', now - SqlAuditStore.RETENTION + timedelta(days=1)),
                )
            )
            await session.commit()

        await SqlFlagStore().set('owner', OFF)

        assert {action for _, action, *_ in await audit()} == {'kept', 'flag.set'}
