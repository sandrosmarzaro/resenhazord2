import pytest
from structlog.testing import capture_logs

from bot.application.chats.group_names import GroupNames
from bot.domain.models.command.config import Platform


@pytest.fixture
def anyio_backend():
    return 'asyncio'


class TestOf:
    @pytest.mark.anyio
    async def test_names_the_groups_of_the_platform(self, mocker):
        names = GroupNames()
        lookup = mocker.AsyncMock(side_effect=['Resenha', None])
        names.register(Platform.WHATSAPP, lookup)

        assert await names.of('whatsapp', ['g@g.us', '1@lid']) == {'g@g.us': 'Resenha'}
        assert lookup.await_args_list == [mocker.call('g@g.us'), mocker.call('1@lid')]

    @pytest.mark.anyio
    async def test_names_nobody_before_the_platform_connects(self):
        assert await GroupNames().of('whatsapp', ['g@g.us']) == {}

    @pytest.mark.anyio
    async def test_leaves_out_only_the_group_it_cannot_read(self, mocker):
        names = GroupNames()
        lookup = mocker.AsyncMock(side_effect=[RuntimeError('not in 123@g.us'), 'Bola'])
        names.register(Platform.WHATSAPP, lookup)

        with capture_logs() as logs:
            named = await names.of('whatsapp', ['g@g.us', 'b@g.us'])

        assert named == {'b@g.us': 'Bola'}
        assert [(log['event'], log['error_type']) for log in logs] == [
            ('group_name_unavailable', 'RuntimeError')
        ]
