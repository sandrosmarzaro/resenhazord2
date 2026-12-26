import asyncio

import pytest
from sqlalchemy import text
from testcontainers.postgres import PostgresContainer

from bot.domain.models.blocked_member import BlockedMember
from bot.domain.models.chat_config import ChatKey, ChatPolicy, ChatType
from bot.infrastructure.config_store import SqlConfigStore
from bot.infrastructure.database import Database
from bot.infrastructure.known_groups import known_groups
from bot.infrastructure.models import Base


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
async def store(database_url):
    Database.reset()
    Database.configure(database_url)
    async with Database.engine().begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.execute(text('TRUNCATE chat, command_override RESTART IDENTITY CASCADE'))

    yield SqlConfigStore()

    await Database.close()


# One round can pass by luck of scheduling; twenty can't.
ROUNDS = 20
PN = '5527900000003@s.whatsapp.net'
LID = '123456789012345@lid'


async def wipe() -> None:
    async with Database.engine().begin() as connection:
        await connection.execute(text('TRUNCATE chat, command_override RESTART IDENTITY CASCADE'))


def group_key(native_id: str = '120@g.us') -> ChatKey:
    return ChatKey(platform='whatsapp', native_id=native_id, type=ChatType.GROUP)


class TestLoad:
    @pytest.mark.anyio
    async def test_unknown_chat_returns_open_default(self, store):
        config = await store.load('whatsapp', 'never-seen@g.us')

        assert config.policy is ChatPolicy.OPEN
        assert config.overrides == {}
        assert config.dev_admin is False

    @pytest.mark.anyio
    async def test_reflects_a_stored_override(self, store):
        await store.set_override(group_key(), 'hentai', enabled=True)

        config = await store.load('whatsapp', '120@g.us')

        assert config.override_for('hentai') is True


class TestSetOverride:
    @pytest.mark.anyio
    async def test_creates_chat_and_override(self, store):
        await store.set_override(group_key(), 'fuck', enabled=False)

        config = await store.load('whatsapp', '120@g.us')

        assert config.overrides == {'fuck': False}

    @pytest.mark.anyio
    async def test_second_write_updates_not_duplicates(self, store):
        await store.set_override(group_key(), 'fuck', enabled=False)
        await store.set_override(group_key(), 'fuck', enabled=True)

        config = await store.load('whatsapp', '120@g.us')

        assert config.overrides == {'fuck': True}


class TestClearOverride:
    @pytest.mark.anyio
    async def test_removes_the_override(self, store):
        await store.set_override(group_key(), 'fuck', enabled=False)

        await store.clear_override(group_key(), 'fuck')

        config = await store.load('whatsapp', '120@g.us')
        assert config.overrides == {}

    @pytest.mark.anyio
    async def test_clear_on_unknown_chat_is_noop(self, store):
        await store.clear_override(group_key('absent@g.us'), 'fuck')

        config = await store.load('whatsapp', 'absent@g.us')
        assert config.overrides == {}


class TestSetPolicy:
    @pytest.mark.anyio
    async def test_sets_curated_policy(self, store):
        await store.set_policy(group_key(), ChatPolicy.CURATED)

        config = await store.load('whatsapp', '120@g.us')

        assert config.policy is ChatPolicy.CURATED


class TestSetDevAdmin:
    @pytest.mark.anyio
    async def test_a_chat_created_by_another_write_starts_off(self, store):
        await store.set_policy(group_key(), ChatPolicy.OPEN)

        config = await store.load('whatsapp', '120@g.us')

        assert config.dev_admin is False

    @pytest.mark.anyio
    async def test_turns_the_flag_on(self, store):
        await store.set_dev_admin(group_key(), enabled=True)

        config = await store.load('whatsapp', '120@g.us')

        assert config.dev_admin is True

    @pytest.mark.anyio
    async def test_turns_the_flag_back_off(self, store):
        await store.set_dev_admin(group_key(), enabled=True)
        await store.set_dev_admin(group_key(), enabled=False)

        config = await store.load('whatsapp', '120@g.us')

        assert config.dev_admin is False

    @pytest.mark.anyio
    async def test_keeps_the_policy_and_overrides(self, store):
        await store.set_policy(group_key(), ChatPolicy.CURATED)
        await store.set_override(group_key(), 'hentai', enabled=True)

        await store.set_dev_admin(group_key(), enabled=True)

        config = await store.load('whatsapp', '120@g.us')
        assert config.policy is ChatPolicy.CURATED
        assert config.overrides == {'hentai': True}


class TestBlockMembers:
    @pytest.mark.anyio
    async def test_an_unknown_chat_blocks_nobody(self, store):
        config = await store.load('whatsapp', 'never-seen@g.us')

        assert config.blocked == ()

    @pytest.mark.anyio
    async def test_stores_both_forms_of_a_member(self, store):
        await store.block_members(group_key(), [BlockedMember(key=PN, alt_key=LID)])

        config = await store.load('whatsapp', '120@g.us')

        assert config.blocked == (BlockedMember(key=PN, alt_key=LID),)

    @pytest.mark.anyio
    async def test_blocking_again_stores_one(self, store):
        await store.block_members(group_key(), [BlockedMember(key=PN, alt_key=LID)])
        await store.block_members(group_key(), [BlockedMember(key=PN, alt_key=LID)])

        config = await store.load('whatsapp', '120@g.us')

        assert config.blocked == (BlockedMember(key=PN, alt_key=LID),)

    @pytest.mark.anyio
    async def test_a_block_stays_in_its_own_chat(self, store):
        await store.block_members(group_key(), [BlockedMember(key=PN)])

        config = await store.load('whatsapp', 'other@g.us')

        assert config.blocked == ()

    @pytest.mark.anyio
    async def test_keeps_the_overrides(self, store):
        await store.set_override(group_key(), 'hentai', enabled=True)

        await store.block_members(group_key(), [BlockedMember(key=PN)])

        config = await store.load('whatsapp', '120@g.us')
        assert config.overrides == {'hentai': True}


class TestUnblockMembers:
    @pytest.mark.anyio
    async def test_removes_a_member_named_by_the_alternate_form(self, store):
        await store.block_members(group_key(), [BlockedMember(key=PN, alt_key=LID)])

        await store.unblock_members(group_key(), [BlockedMember(key=LID)])

        config = await store.load('whatsapp', '120@g.us')
        assert config.blocked == ()

    @pytest.mark.anyio
    async def test_leaves_the_other_members(self, store):
        other = BlockedMember(key='5527900000004@s.whatsapp.net')
        await store.block_members(group_key(), [BlockedMember(key=PN), other])

        await store.unblock_members(group_key(), [BlockedMember(key=PN)])

        config = await store.load('whatsapp', '120@g.us')
        assert config.blocked == (other,)

    @pytest.mark.anyio
    async def test_unblocking_on_an_unknown_chat_is_a_noop(self, store):
        await store.unblock_members(group_key('absent@g.us'), [BlockedMember(key=PN)])

        config = await store.load('whatsapp', 'absent@g.us')
        assert config.blocked == ()


class TestConcurrentWrites:
    @pytest.mark.anyio
    async def test_same_override_in_a_new_chat_stores_one(self, store):
        for _ in range(ROUNDS):
            await wipe()

            await asyncio.gather(
                *(store.set_override(group_key(), 'fuck', enabled=False) for _ in range(2))
            )

            config = await store.load('whatsapp', '120@g.us')
            assert config.overrides == {'fuck': False}

    @pytest.mark.anyio
    async def test_same_override_in_an_existing_chat_stores_one(self, store):
        for _ in range(ROUNDS):
            await wipe()
            await store.set_policy(group_key(), ChatPolicy.OPEN)

            await asyncio.gather(
                *(store.set_override(group_key(), 'fuck', enabled=False) for _ in range(2))
            )

            config = await store.load('whatsapp', '120@g.us')
            assert config.overrides == {'fuck': False}

    @pytest.mark.anyio
    async def test_different_overrides_in_a_new_chat_store_both(self, store):
        for _ in range(ROUNDS):
            await wipe()

            await asyncio.gather(
                store.set_override(group_key(), 'fuck', enabled=False),
                store.set_override(group_key(), 'hentai', enabled=True),
            )

            config = await store.load('whatsapp', '120@g.us')
            assert config.overrides == {'fuck': False, 'hentai': True}

    @pytest.mark.anyio
    async def test_same_policy_in_a_new_chat_creates_one_chat(self, store):
        for _ in range(ROUNDS):
            await wipe()

            await asyncio.gather(
                *(store.set_policy(group_key(), ChatPolicy.CURATED) for _ in range(2))
            )

            config = await store.load('whatsapp', '120@g.us')
            assert config.policy is ChatPolicy.CURATED

    @pytest.mark.anyio
    async def test_same_block_twice_in_a_new_chat_stores_one(self, store):
        member = BlockedMember(key=PN, alt_key=LID)
        for _ in range(ROUNDS):
            await wipe()

            await asyncio.gather(*(store.block_members(group_key(), [member]) for _ in range(2)))

            config = await store.load('whatsapp', '120@g.us')
            assert config.blocked == (member,)

    @pytest.mark.anyio
    async def test_same_reset_twice_clears_the_override(self, store):
        for _ in range(ROUNDS):
            await wipe()
            await store.set_override(group_key(), 'fuck', enabled=False)

            await asyncio.gather(*(store.clear_override(group_key(), 'fuck') for _ in range(2)))

            config = await store.load('whatsapp', '120@g.us')
            assert config.overrides == {}


class TestKnownGroups:
    @pytest.mark.anyio
    async def test_lists_the_groups_of_one_platform_and_no_private_chat(self, store):
        await store.set_policy(group_key('1@g.us'), ChatPolicy.OPEN)
        await store.set_policy(ChatKey('telegram', '-1', ChatType.GROUP), ChatPolicy.OPEN)
        await store.set_policy(ChatKey('whatsapp', '55@lid', ChatType.PRIVATE), ChatPolicy.OPEN)

        assert await known_groups('whatsapp') == ['1@g.us']
