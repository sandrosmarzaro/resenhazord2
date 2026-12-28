import asyncio
from uuid import UUID

import pytest

from bot.application.chats.config_service import ConfigService
from bot.application.chats.group_names import GroupNames
from bot.application.chats.live_roles import LiveRoles
from bot.application.chats.member_groups import MemberGroup, MemberGroups
from bot.application.commands.bot_switches import BotSwitches
from bot.domain.models.chats.chat_config import ChatConfig
from bot.domain.models.chats.switches import Switches
from bot.domain.models.command.config import Platform
from bot.domain.models.people.blocked_member import BlockedMember
from bot.domain.models.people.global_block import BlockKind, GlobalBlock
from bot.domain.models.people.member_session import MemberRole, MemberSession
from bot.domain.services.group.group_admin import GroupAdminService
from bot.infrastructure.database.switch_store import SqlSwitchStore
from bot.infrastructure.mongo.dev_list_store import MongoDevCheck

PERSON = MemberSession(sub='telegram:42', chat='telegram:', role=MemberRole.MEMBER, login_at=0)


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def standings():
    return {'-1': MemberRole.ADMIN, '-2': None, '-3': MemberRole.MEMBER}


@pytest.fixture
def configs():
    return {}


@pytest.fixture
def store(mocker, configs):
    async def load(_platform, chat):
        return configs.get(chat, ChatConfig())

    return mocker.AsyncMock(load=load)


@pytest.fixture
def roles(store):
    return LiveRoles(GroupAdminService(store, MongoDevCheck()))


@pytest.fixture
def switches():
    return BotSwitches(SqlSwitchStore())


@pytest.fixture
def groups(mocker, standings, store, roles, switches):
    async def standing(chat, _person):
        return standings[chat]

    async def name(chat):
        return {'-1': 'Resenha hoje', '-3': 'Bola'}[chat]

    roles.register(Platform.TELEGRAM, standing)
    names = GroupNames()
    names.register(Platform.TELEGRAM, name)
    known = mocker.AsyncMock(return_value={'-1': 'Resenha', '-2': 'Outro', '-3': ''})
    return MemberGroups(known, roles, names, ConfigService(store, switches))


class TestOf:
    @pytest.mark.anyio
    async def test_lists_only_the_groups_the_person_is_in(self, groups):
        assert await groups.of(PERSON) == [
            MemberGroup('telegram:-3', 'Bola', MemberRole.MEMBER),
            MemberGroup('telegram:-1', 'Resenha', MemberRole.ADMIN),
        ]

    @pytest.mark.anyio
    async def test_leaves_out_a_group_where_the_person_is_blocked(self, groups, configs):
        configs['-3'] = ChatConfig(blocked=(BlockedMember(key='telegram:42'),))

        assert [group.chat for group in await groups.of(PERSON)] == ['telegram:-1']

    @pytest.mark.anyio
    async def test_a_group_that_never_answers_does_not_hold_the_others(
        self, groups, roles, mocker, standings
    ):
        mocker.patch.object(MemberGroups, 'TIMEOUT_SECONDS', 0.01)
        silent = asyncio.Event()

        async def standing(chat, _person):
            if chat == '-1':
                await silent.wait()
            return standings[chat]

        roles.register(Platform.TELEGRAM, standing)

        assert [group.chat for group in await groups.of(PERSON)] == ['telegram:-3']


class TestEnter:
    @pytest.mark.anyio
    async def test_a_blocked_person_never_gets_in(self, groups, configs):
        configs['-1'] = ChatConfig(blocked=(BlockedMember(key='telegram:42'),))

        assert await groups.enter(PERSON, 'telegram:-1') is None

    @pytest.mark.anyio
    async def test_a_block_stored_under_the_other_id_still_counts(
        self, groups, roles, configs, mocker
    ):
        other_id = mocker.AsyncMock(return_value='77@lid')
        standing = mocker.AsyncMock(return_value=MemberRole.MEMBER)
        roles.register(Platform.TELEGRAM, standing, other_id)
        configs['-1'] = ChatConfig(blocked=(BlockedMember(key='77@lid'),))

        assert await groups.enter(PERSON, 'telegram:-1') is None
        other_id.assert_awaited_once_with('-1', '42')


class TestIgnores:
    @pytest.mark.parametrize(
        ('kind', 'native_id', 'ignored'),
        [
            (BlockKind.PERSON, 'telegram:42', True),
            (BlockKind.PERSON, 'telegram:43', False),
            (BlockKind.GROUP, '-1', True),
            (BlockKind.GROUP, '-3', False),
        ],
    )
    def test_follows_the_global_blocks(self, groups, switches, kind, native_id, ignored):
        block = GlobalBlock(UUID(int=1), Platform.TELEGRAM, kind, native_id)
        switches.current = Switches(blocks=(block,))

        assert groups.ignores(PERSON.at('-1')) is ignored
