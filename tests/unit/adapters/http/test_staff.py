import time
from dataclasses import replace
from http import HTTPStatus
from uuid import UUID

import httpx
import pytest

from bot.adapters.http.app import app
from bot.adapters.http.auth.member_auth import MemberAuth
from bot.adapters.http.auth.owner_auth import OwnerAuth
from bot.application.commands.bot_switches import BotSwitches
from bot.domain.models.chats.switches import Maintenance
from bot.domain.models.people.member_session import MemberRole, MemberSession
from bot.infrastructure.access.owner_tokens import OwnerTokens
from bot.infrastructure.access.session_tokens import SessionTokens
from bot.infrastructure.database.audit_store import SqlAuditStore
from bot.infrastructure.database.switch_store import SqlSwitchStore
from bot.infrastructure.mongo.dev_list_store import MongoDevCheck

ORIGIN = 'https://panel.test'
SECRET = b's' * 32
MEMBERS = SessionTokens(SECRET)
STAFF = SessionTokens(SECRET, audience='staff')
OWNERS = OwnerTokens(SECRET)
NOW = int(time.time())
DEV = MemberSession('telegram:42', 'telegram:-1', MemberRole.MEMBER, NOW, 'Resenha')
AS_STAFF = replace(DEV, chat='telegram:', role=MemberRole.DEV, name='')


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def devs(mocker):
    devs = mocker.create_autospec(MongoDevCheck, instance=True)
    devs.is_dev.return_value = True
    return devs


@pytest.fixture
def switches(mocker):
    switches = BotSwitches(mocker.create_autospec(SqlSwitchStore, instance=True))
    mocker.patch.object(switches, 'reload')
    return switches


@pytest.fixture
async def client(mocker, devs, switches):
    members = MemberAuth(MEMBERS, *[mocker.Mock()] * 4, ORIGIN)
    owner = OwnerAuth(mocker.Mock(), OWNERS, frozenset(), ORIGIN)
    audit = mocker.create_autospec(SqlAuditStore, instance=True)
    audit.latest.return_value = []
    state = {'member_auth': members, 'owner_auth': owner, 'switches': switches}
    for key, value in state.items():
        mocker.patch.object(app.state, key, value, create=True)
    mocker.patch.object(app.state, 'chats', mocker.Mock(), create=True)
    app.dependency_overrides[MongoDevCheck] = lambda: devs
    app.dependency_overrides[SqlAuditStore] = lambda: audit
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url='https://api.test', headers={'Origin': ORIGIN}
    ) as client:
        yield client
    app.dependency_overrides.clear()


def wear(client, **cookies: str) -> None:
    client.headers['Cookie'] = '; '.join(f'__Host-{name}={one}' for name, one in cookies.items())


class TestEnter:
    @pytest.mark.anyio
    async def test_a_dev_gets_a_session_of_their_own(self, client, devs):
        wear(client, member=MEMBERS.issue(DEV))

        response = await client.post('/v1/staff/session')

        assert response.status_code == HTTPStatus.NO_CONTENT
        assert STAFF.read(response.cookies['__Host-staff']) == AS_STAFF
        attributes = set(response.headers['set-cookie'].lower().split('; ')[1:])
        assert attributes == {'httponly', 'max-age=900', 'path=/', 'samesite=strict', 'secure'}
        devs.is_dev.assert_awaited_once_with('telegram:42')

    @pytest.mark.anyio
    async def test_anyone_else_is_refused(self, client, devs):
        devs.is_dev.return_value = False
        wear(client, member=MEMBERS.issue(DEV))

        response = await client.post('/v1/staff/session')

        assert response.status_code == HTTPStatus.FORBIDDEN
        assert 'set-cookie' not in response.headers

    @pytest.mark.anyio
    async def test_renewing_keeps_the_limit_of_the_login(self, client):
        wear(client, staff=STAFF.issue(replace(AS_STAFF, login_at=NOW - 60)))

        response = await client.post('/v1/staff/session')

        assert STAFF.read(response.cookies['__Host-staff']).login_at == NOW - 60

    @pytest.mark.anyio
    async def test_the_latest_login_counts(self, client):
        old = STAFF.issue(replace(AS_STAFF, login_at=NOW - 60))
        wear(client, staff=old, member=MEMBERS.issue(DEV))

        response = await client.post('/v1/staff/session')

        assert STAFF.read(response.cookies['__Host-staff']).login_at == NOW

    @pytest.mark.anyio
    @pytest.mark.parametrize('method', ['GET', 'POST'])
    async def test_needs_a_login(self, client, method):
        response = await client.request(method, '/v1/staff/session')

        assert response.status_code == HTTPStatus.UNAUTHORIZED

    @pytest.mark.anyio
    async def test_comes_from_the_panel(self, client):
        wear(client, member=MEMBERS.issue(DEV))

        response = await client.post('/v1/staff/session', headers={'Origin': 'https://x.test'})

        assert response.status_code == HTTPStatus.FORBIDDEN

    @pytest.mark.anyio
    @pytest.mark.parametrize('allowed', [True, False])
    async def test_tells_who_may_enter(self, client, devs, allowed):
        devs.is_dev.return_value = allowed
        wear(client, member=MEMBERS.issue(DEV))

        response = await client.get('/v1/staff/session')

        assert response.json() == {'allowed': allowed}


class TestMe:
    @pytest.mark.anyio
    async def test_a_dev_may_do_less_than_the_owner(self, client):
        wear(client, staff=STAFF.issue(AS_STAFF))

        response = await client.get('/v1/staff/me')

        assert response.json() == {
            'actor': 'telegram:42',
            'scopes': ['announcements', 'audit', 'chats', 'flags', 'health', 'usage'],
        }

    @pytest.mark.anyio
    async def test_the_owner_comes_first(self, client):
        wear(client, owner=OWNERS.issue('owner@panel.test'), staff=STAFF.issue(AS_STAFF))

        response = await client.get('/v1/staff/me')

        assert response.json() == {
            'actor': 'owner',
            'scopes': [
                'announcements',
                'audit',
                'blocks',
                'chats',
                'curation',
                'devs',
                'flags',
                'health',
                'ops',
                'usage',
            ],
        }


class TestDevSession:
    @pytest.mark.anyio
    async def test_reads_the_audit(self, client):
        wear(client, staff=STAFF.issue(AS_STAFF))

        assert (await client.get('/v1/audit')).status_code == HTTPStatus.OK

    @pytest.mark.anyio
    async def test_a_change_is_recorded_under_the_dev(self, client, switches):
        wear(client, staff=STAFF.issue(AS_STAFF))

        response = await client.put('/v1/maintenance', json={'enabled': True})

        assert response.status_code == HTTPStatus.NO_CONTENT
        switches.store.set_maintenance.assert_awaited_once_with(
            'telegram:42', Maintenance(enabled=True)
        )

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        'address',
        [
            '/v1/blocks',
            '/v1/blocks/groups',
            '/v1/devs',
            '/v1/curation/items',
            '/v1/ops/platforms',
            '/v1/ops/whatsapp',
            '/v1/ops/dlq',
            '/v1/ops/traffic',
        ],
    )
    async def test_stays_out_of_what_is_the_owners(self, client, address):
        wear(client, staff=STAFF.issue(AS_STAFF))

        assert (await client.get(address)).status_code == HTTPStatus.FORBIDDEN

    @pytest.mark.anyio
    async def test_sees_the_groups_but_does_not_leave_them(self, client):
        wear(client, staff=STAFF.issue(AS_STAFF))

        response = await client.delete(f'/v1/chats/{UUID(int=1)}')

        assert response.status_code == HTTPStatus.FORBIDDEN

    @pytest.mark.anyio
    async def test_ends_once_off_the_dev_list(self, client, devs):
        devs.is_dev.return_value = False
        wear(client, staff=STAFF.issue(AS_STAFF))

        assert (await client.get('/v1/staff/me')).status_code == HTTPStatus.UNAUTHORIZED

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('cookie', 'tokens'),
        [('staff', MEMBERS), ('owner', STAFF), ('member', STAFF)],
        ids=['member as staff', 'staff as owner', 'staff as member'],
    )
    async def test_no_session_passes_as_another(self, client, cookie, tokens):
        # Issued now, so it is refused for what it is and not for being old.
        wear(client, **{cookie: tokens.issue(replace(DEV, login_at=int(time.time())))})

        for address in ('/v1/staff/me', '/v1/staff/session'):
            assert (await client.get(address)).status_code == HTTPStatus.UNAUTHORIZED
