import asyncio

import pytest
from structlog.testing import capture_logs

from bot.application.chats.live_roles import LiveRoles, RoleUnavailableError
from bot.domain.models.command.config import Platform
from bot.domain.models.people.member_session import MemberRole, MemberSession
from bot.domain.services.group.group_admin import GroupAdminService


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def dev_list(mocker):
    return mocker.AsyncMock(is_dev=mocker.AsyncMock(return_value=False))


@pytest.fixture
def config(mocker):
    return mocker.Mock(dev_admin=False)


@pytest.fixture
def roles(mocker, dev_list, config):
    store = mocker.AsyncMock(load=mocker.AsyncMock(return_value=config))
    return LiveRoles(GroupAdminService(store, dev_list))


def _session(chat: str = 'telegram:-100', sub: str = 'telegram:42') -> MemberSession:
    return MemberSession(sub=sub, chat=chat, role=MemberRole.ADMIN, login_at=0)


class TestOf:
    @pytest.mark.anyio
    @pytest.mark.parametrize('standing', [MemberRole.ADMIN, MemberRole.MEMBER, None])
    async def test_answers_with_what_the_platform_says_now(self, roles, mocker, standing):
        lookup = mocker.AsyncMock(return_value=standing)
        roles.register(Platform.TELEGRAM, lookup)

        assert await roles.of(_session()) is standing
        lookup.assert_awaited_once_with('-100', '42')

    @pytest.mark.anyio
    async def test_keeps_a_whatsapp_id_whole(self, roles, mocker):
        lookup = mocker.AsyncMock(return_value=MemberRole.MEMBER)
        roles.register(Platform.WHATSAPP, lookup)

        await roles.of(_session('whatsapp:120363@g.us', '5511@s.whatsapp.net'))

        lookup.assert_awaited_once_with('120363@g.us', '5511@s.whatsapp.net')

    @pytest.mark.anyio
    async def test_a_trusted_dev_in_the_chat_stays_a_dev(self, roles, mocker, dev_list, config):
        config.dev_admin = True
        dev_list.is_dev.return_value = True
        roles.register(Platform.TELEGRAM, mocker.AsyncMock(return_value=MemberRole.MEMBER))

        assert await roles.of(_session()) is MemberRole.DEV
        dev_list.is_dev.assert_awaited_once_with('telegram:42')

    @pytest.mark.anyio
    async def test_a_dev_who_left_the_chat_has_no_role(self, roles, mocker, dev_list, config):
        config.dev_admin = True
        dev_list.is_dev.return_value = True
        roles.register(Platform.TELEGRAM, mocker.AsyncMock(return_value=None))

        assert await roles.of(_session()) is None


class TestUnavailable:
    @pytest.mark.anyio
    async def test_a_platform_that_never_connected(self, roles):
        session = _session()

        with pytest.raises(RoleUnavailableError):
            await roles.of(session)

    @pytest.mark.anyio
    async def test_a_platform_that_fails(self, roles, mocker):
        roles.register(Platform.TELEGRAM, mocker.AsyncMock(side_effect=ConnectionError('secret')))
        session = _session()

        with capture_logs() as logs, pytest.raises(RoleUnavailableError):
            await roles.of(session)

        assert [(log['event'], log['error_type']) for log in logs] == [
            ('live_role_unavailable', 'ConnectionError')
        ]

    @pytest.mark.anyio
    async def test_a_platform_that_never_answers(self, roles, mocker):
        mocker.patch.object(LiveRoles, 'TIMEOUT_SECONDS', 0.01)

        async def hang(_chat: str, _person: str) -> None:
            await asyncio.Event().wait()

        roles.register(Platform.TELEGRAM, hang)
        session = _session()

        with pytest.raises(RoleUnavailableError):
            await roles.of(session)
