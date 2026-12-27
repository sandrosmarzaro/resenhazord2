from datetime import date
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import create_async_engine
from testcontainers.postgres import PostgresContainer

from bot.infrastructure.agent import curation_tables  # noqa: F401
from bot.infrastructure.announcements import announcement_tables  # noqa: F401
from bot.infrastructure.database import (
    config_tables,  # noqa: F401
    switch_tables,  # noqa: F401
)
from bot.infrastructure.database.models import Base
from bot.infrastructure.database.schema_migrator import SchemaMigrator
from bot.infrastructure.usage import (
    moment_tables,  # noqa: F401
    usage_tables,  # noqa: F401
)

ALEMBIC_INI = Path(__file__).resolve().parents[2] / 'alembic.ini'
CHAT_TABLES = '21e07392eca2'
DEV_ADMIN = '04501864102e'
BLOCKED_USERS = 'f0bad2d6baa2'
COMMAND_USAGE = 'c3a94e17b5d8'
CURATION = '8d2f6b1c40e7'
SWITCHES = 'a71c05e9d3f4'
GLOBAL_BLOCKS = 'c40f8a6e2b17'
CHAT_PRESENCE = 'e5b27c91a4d6'
ANNOUNCEMENTS = 'b81f3d6c5e20'
ATTACHMENTS = 'c92a4e7d1f38'
SUBSCRIBERS = 'd47b0a9e6c21'
MOMENTS = 'a17c5e8d2b90'


@pytest.fixture(scope='module')
def database_url():
    with PostgresContainer('postgres:17-alpine') as container:
        host = container.get_container_host_ip()
        port = container.get_exposed_port(5432)
        yield (
            f'postgresql+asyncpg://{container.username}:{container.password}'
            f'@{host}:{port}/{container.dbname}'
        )


@pytest.fixture
async def engine(database_url):
    engine = create_async_engine(database_url)
    yield engine
    await engine.dispose()


async def _schema(engine) -> tuple[str, set[str]]:
    async with engine.connect() as connection:
        revision = await connection.scalar(text('SELECT version_num FROM alembic_version'))
        tables = await connection.run_sync(lambda sync: set(inspect(sync).get_table_names()))
    return revision, tables


async def _migrate(engine, step, revision: str) -> None:
    def run(connection) -> None:
        config = Config(ALEMBIC_INI)
        config.attributes['connection'] = connection
        step(config, revision)

    async with engine.begin() as connection:
        await connection.run_sync(run)


async def _unique_keys(engine, table: str) -> list[list[str]]:
    async with engine.connect() as connection:
        constraints = await connection.run_sync(
            lambda sync: inspect(sync).get_unique_constraints(table)
        )
    return [constraint['column_names'] for constraint in constraints]


async def _chat_columns(engine) -> set[str]:
    async with engine.connect() as connection:
        columns = await connection.run_sync(lambda sync: inspect(sync).get_columns('chat'))
    return {column['name'] for column in columns}


class TestUpgrade:
    @pytest.mark.anyio
    async def test_brings_a_fresh_database_to_the_head_revision(self, engine):
        head = ScriptDirectory.from_config(Config(ALEMBIC_INI)).get_current_head()

        await SchemaMigrator.upgrade(engine)

        revision, tables = await _schema(engine)
        assert revision == head
        assert {'chat', 'command_override'} <= tables

    @pytest.mark.anyio
    async def test_running_again_on_the_next_boot_changes_nothing(self, engine):
        await SchemaMigrator.upgrade(engine)
        before = await _schema(engine)

        await SchemaMigrator.upgrade(engine)

        assert await _schema(engine) == before


class TestDevAdminRevision:
    @pytest.mark.anyio
    async def test_leaves_existing_chats_with_the_flag_off(self, engine):
        await _migrate(engine, command.downgrade, 'base')
        await _migrate(engine, command.upgrade, CHAT_TABLES)
        async with engine.begin() as connection:
            await connection.execute(
                text(
                    'INSERT INTO chat (id, platform, native_id, type, default_policy,'
                    " created_at, updated_at) VALUES (gen_random_uuid(), 'whatsapp',"
                    " '120@g.us', 'group', 'open', now(), now())"
                )
            )

        await _migrate(engine, command.upgrade, DEV_ADMIN)

        async with engine.connect() as connection:
            assert await connection.scalar(text('SELECT dev_admin FROM chat')) is False

    @pytest.mark.anyio
    async def test_downgrade_drops_the_column(self, engine):
        await _migrate(engine, command.upgrade, DEV_ADMIN)

        await _migrate(engine, command.downgrade, CHAT_TABLES)

        assert 'dev_admin' not in await _chat_columns(engine)


class TestBlockedUserRevision:
    @pytest.mark.anyio
    async def test_creates_the_table_unique_per_chat_and_user(self, engine):
        await _migrate(engine, command.downgrade, 'base')

        await _migrate(engine, command.upgrade, BLOCKED_USERS)

        assert await _unique_keys(engine, 'chat_blocked_user') == [['chat_id', 'user_key']]

    @pytest.mark.anyio
    async def test_downgrade_drops_the_table(self, engine):
        await _migrate(engine, command.upgrade, BLOCKED_USERS)

        await _migrate(engine, command.downgrade, DEV_ADMIN)

        _, tables = await _schema(engine)
        assert 'chat_blocked_user' not in tables


class TestCommandUsageRevision:
    @pytest.mark.anyio
    async def test_creates_the_table_unique_per_chat_command_and_day(self, engine):
        await _migrate(engine, command.downgrade, 'base')

        await _migrate(engine, command.upgrade, COMMAND_USAGE)

        assert await _unique_keys(engine, 'command_usage_daily') == [
            ['chat_id', 'command_name', 'day']
        ]

    @pytest.mark.anyio
    async def test_downgrade_drops_the_table(self, engine):
        await _migrate(engine, command.upgrade, COMMAND_USAGE)

        await _migrate(engine, command.downgrade, BLOCKED_USERS)

        _, tables = await _schema(engine)
        assert 'command_usage_daily' not in tables


class TestCurationRevision:
    @pytest.mark.anyio
    async def test_indexes_the_items_by_day(self, engine):
        await _migrate(engine, command.downgrade, 'base')

        await _migrate(engine, command.upgrade, CURATION)

        async with engine.connect() as connection:
            indexes = await connection.run_sync(
                lambda sync: inspect(sync).get_indexes('curation_item')
            )
        assert [index['column_names'] for index in indexes] == [['day']]

    @pytest.mark.anyio
    async def test_downgrade_drops_the_tables(self, engine):
        await _migrate(engine, command.upgrade, CURATION)

        await _migrate(engine, command.downgrade, COMMAND_USAGE)

        _, tables = await _schema(engine)
        assert not {'curation_item', 'agent_example'} & tables


class TestSwitchesRevision:
    @pytest.mark.anyio
    async def test_downgrade_drops_the_tables(self, engine):
        await _migrate(engine, command.upgrade, SWITCHES)

        await _migrate(engine, command.downgrade, CURATION)

        _, tables = await _schema(engine)
        assert not {'flag', 'maintenance', 'audit_entry'} & tables


class TestGlobalBlocksRevision:
    @pytest.mark.anyio
    async def test_downgrade_drops_the_tables(self, engine):
        await _migrate(engine, command.upgrade, GLOBAL_BLOCKS)

        await _migrate(engine, command.downgrade, SWITCHES)

        _, tables = await _schema(engine)
        assert 'global_block' not in tables


class TestAnnouncementsRevision:
    @pytest.mark.anyio
    async def test_creates_what_the_models_declare(self, engine):
        await _migrate(engine, command.downgrade, 'base')

        await _migrate(engine, command.upgrade, MOMENTS)

        async with engine.connect() as connection:
            differences = await connection.run_sync(
                lambda sync: compare_metadata(MigrationContext.configure(sync), Base.metadata)
            )
        assert differences == []

    @pytest.mark.anyio
    async def test_downgrade_drops_the_tables(self, engine):
        await _migrate(engine, command.upgrade, SUBSCRIBERS)
        # The last test may have left the newest tables.
        await _migrate(engine, command.downgrade, SUBSCRIBERS)

        _, everything = await _schema(engine)
        await _migrate(engine, command.downgrade, ANNOUNCEMENTS)
        _, before = await _schema(engine)
        await _migrate(engine, command.downgrade, CHAT_PRESENCE)

        _, after = await _schema(engine)
        assert everything - before == {'announcement_attachment', 'subscriber'}
        assert before - after == {'announcement', 'announcement_delivery'}


class TestMomentsRevision:
    @pytest.mark.anyio
    async def test_downgrade_drops_the_tables(self, engine):
        await _migrate(engine, command.upgrade, MOMENTS)
        _, before = await _schema(engine)

        await _migrate(engine, command.downgrade, SUBSCRIBERS)

        _, after = await _schema(engine)
        assert before - after == {'command_moment', 'chat_visit'}


class TestChatPresenceRevision:
    @pytest.mark.anyio
    async def test_the_last_command_of_each_chat_dates_it(self, engine):
        await _migrate(engine, command.downgrade, 'base')
        await _migrate(engine, command.upgrade, GLOBAL_BLOCKS)
        chat = (
            'INSERT INTO chat (id, platform, native_id, type, default_policy, dev_admin,'
            " created_at, updated_at) VALUES (gen_random_uuid(), 'whatsapp', '1@g.us', 'group',"
            " 'open', false, now(), now())"
        )
        usage = (
            'INSERT INTO command_usage_daily (id, chat_id, command_name, day, count, created_at,'
            " updated_at) SELECT gen_random_uuid(), id, 'd20', day, 1, now(), now()"
            " FROM chat, (VALUES (date '2026-12-01'), (date '2026-12-20')) AS days (day)"
        )
        async with engine.begin() as connection:
            await connection.execute(text(chat))
            await connection.execute(text(usage))

        await _migrate(engine, command.upgrade, CHAT_PRESENCE)

        async with engine.connect() as connection:
            seen = await connection.scalar(text('SELECT last_seen_on FROM chat'))
        assert seen == date(2026, 12, 20)

    @pytest.mark.anyio
    async def test_downgrade_drops_the_columns(self, engine):
        await _migrate(engine, command.upgrade, CHAT_PRESENCE)

        await _migrate(engine, command.downgrade, GLOBAL_BLOCKS)

        assert not {'name', 'last_seen_on', 'left_at'} & await _chat_columns(engine)
