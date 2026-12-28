from http import HTTPStatus
from uuid import UUID

import httpx
import pytest

from bot.adapters.http.app import app
from bot.adapters.http.auth.owner_auth import OwnerAuth
from bot.adapters.http.endpoints.v1.group import blocks
from bot.adapters.http.endpoints.v1.staff.devs import dev_roster
from bot.application.chats.dev_roster import DevRoster
from bot.application.chats.group_names import GroupNames
from bot.application.chats.people import People
from bot.application.commands.bot_switches import BotSwitches
from bot.domain.models.chats.switches import Switches
from bot.domain.models.command.config import Platform
from bot.domain.models.people.global_block import BlockKind, GlobalBlock
from bot.infrastructure.access.owner_tokens import OwnerTokens
from bot.infrastructure.database.block_store import SqlBlockStore
from bot.infrastructure.database.chat_store import SqlChatStore
from bot.infrastructure.database.switch_store import SqlSwitchStore

ORIGIN = 'https://panel.test'
TOKENS = OwnerTokens(b's' * 32)
PHONE = '5511@s.whatsapp.net'
BLOCK = GlobalBlock(UUID(int=1), Platform.WHATSAPP, BlockKind.PERSON, PHONE, '77@lid')
ADDRESS = f'/v1/blocks/{BLOCK.id}'
PERSON = {'platform': 'whatsapp', 'kind': 'person', 'id': '5511'}
GROUP = {'platform': 'whatsapp', 'kind': 'group', 'id': '1@g.us'}
READS = [('GET', '/v1/blocks', None), ('GET', '/v1/blocks/groups', None)]
WRITES = [('POST', '/v1/blocks', PERSON), ('DELETE', ADDRESS, None)]


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def roster(mocker):
    roster = mocker.create_autospec(DevRoster, instance=True)
    roster.has_any.return_value = False
    return roster


@pytest.fixture
def store(mocker):
    mocker.patch.object(blocks, 'uuid7', return_value=BLOCK.id)
    return mocker.create_autospec(SqlBlockStore, instance=True)


@pytest.fixture
def switches(mocker):
    switches = BotSwitches(SqlSwitchStore())
    mocker.patch.object(switches, 'reload')
    switches.current = Switches(blocks=(BLOCK,))
    return switches


@pytest.fixture
async def anyone(mocker, roster, store, switches):
    async def known(platform):
        groups = {'whatsapp': {'1@g.us': 'Resenha', '2@g.us': ''}, 'telegram': {'-3': ''}}
        return groups.get(platform, {})

    async def name(chat):
        return {'1@g.us': 'Resenha'}.get(chat)

    names = GroupNames()
    names.register(Platform.WHATSAPP, name)
    people = mocker.create_autospec(People, instance=True)
    people.ids_of.return_value = [PHONE, '77@lid']
    chats = mocker.create_autospec(SqlChatStore, instance=True)
    chats.names.side_effect = known
    auth = OwnerAuth(mocker.Mock(), TOKENS, frozenset(), ORIGIN)
    state = {'owner_auth': auth, 'people': people, 'switches': switches, 'group_names': names}
    for key, value in state.items():
        mocker.patch.object(app.state, key, value, create=True)
    app.dependency_overrides[SqlBlockStore] = lambda: store
    app.dependency_overrides[SqlChatStore] = lambda: chats
    app.dependency_overrides[dev_roster] = lambda: roster
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='https://api.test') as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
def owner(anyone):
    anyone.headers['Cookie'] = f'__Host-owner={TOKENS.issue("owner@panel.test")}'
    anyone.headers['Origin'] = ORIGIN
    return anyone


class TestAccess:
    @pytest.mark.anyio
    @pytest.mark.parametrize(('method', 'address', 'body'), READS + WRITES)
    async def test_only_the_owner(self, anyone, method, address, body):
        response = await anyone.request(method, address, json=body)

        assert response.status_code == HTTPStatus.UNAUTHORIZED

    @pytest.mark.anyio
    @pytest.mark.parametrize(('method', 'address', 'body'), WRITES)
    async def test_a_write_comes_from_the_panel(self, owner, method, address, body):
        owner.headers['Origin'] = 'https://other.test'

        response = await owner.request(method, address, json=body)

        assert response.status_code == HTTPStatus.FORBIDDEN


class TestList:
    @pytest.mark.anyio
    async def test_reads_the_blocks_and_names_the_groups(self, owner, switches):
        group = GlobalBlock(UUID(int=2), Platform.WHATSAPP, BlockKind.GROUP, '1@g.us')
        switches.current = Switches(blocks=(group, BLOCK))

        response = await owner.get('/v1/blocks')

        assert response.json() == [
            {
                'block': {
                    'id': str(group.id),
                    'platform': 'whatsapp',
                    'kind': 'group',
                    'native_id': '1@g.us',
                    'alt_id': None,
                },
                'name': 'Resenha',
            },
            {
                'block': {
                    'id': str(BLOCK.id),
                    'platform': 'whatsapp',
                    'kind': 'person',
                    'native_id': PHONE,
                    'alt_id': '77@lid',
                },
                'name': None,
            },
        ]

    @pytest.mark.anyio
    async def test_the_groups_come_by_name_and_the_unnamed_last(self, owner):
        response = await owner.get('/v1/blocks/groups')

        assert response.json() == [
            {'platform': 'whatsapp', 'id': '1@g.us', 'name': 'Resenha'},
            {'platform': 'whatsapp', 'id': '2@g.us', 'name': ''},
            {'platform': 'telegram', 'id': '-3', 'name': ''},
        ]


class TestAdd:
    @pytest.mark.anyio
    async def test_a_person_under_every_id(self, owner, store, switches):
        response = await owner.post('/v1/blocks', json=PERSON)

        assert response.status_code == HTTPStatus.NO_CONTENT
        store.add.assert_awaited_once_with('owner', BLOCK)
        switches.reload.assert_awaited_once_with()

    @pytest.mark.anyio
    async def test_a_group_the_bot_knows(self, owner, store):
        response = await owner.post('/v1/blocks', json=GROUP)

        assert response.status_code == HTTPStatus.NO_CONTENT
        store.add.assert_awaited_once_with(
            'owner', GlobalBlock(BLOCK.id, Platform.WHATSAPP, BlockKind.GROUP, '1@g.us')
        )

    @pytest.mark.anyio
    async def test_no_group_it_never_saw(self, owner, store):
        response = await owner.post('/v1/blocks', json=GROUP | {'id': '9@g.us'})

        assert response.status_code == HTTPStatus.NOT_FOUND
        store.add.assert_not_awaited()

    @pytest.mark.anyio
    async def test_never_a_dev(self, owner, store, roster):
        roster.has_any.return_value = True

        response = await owner.post('/v1/blocks', json=PERSON)

        assert response.status_code == HTTPStatus.CONFLICT
        roster.has_any.assert_awaited_once_with([PHONE, '77@lid'])
        store.add.assert_not_awaited()


class TestRemove:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('existed', 'status'), [(True, HTTPStatus.NO_CONTENT), (False, HTTPStatus.NOT_FOUND)]
    )
    async def test_lifts_one(self, owner, store, existed, status):
        store.remove.return_value = existed

        response = await owner.delete(ADDRESS)

        assert response.status_code == status
        store.remove.assert_awaited_once_with('owner', BLOCK.id)
