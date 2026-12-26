import pytest
from structlog.testing import capture_logs

from bot.application.group_names import GroupNames


@pytest.fixture
def anyio_backend():
    return 'asyncio'


class TestOf:
    @pytest.mark.anyio
    async def test_names_only_the_groups(self, mock_whatsapp):
        mock_whatsapp.group_metadata.return_value = {'subject': 'Resenha'}
        names = GroupNames()
        names.connect(mock_whatsapp)

        assert await names.of({'g@g.us', '1@lid'}) == {'g@g.us': 'Resenha'}
        mock_whatsapp.group_metadata.assert_awaited_once_with('g@g.us')

    @pytest.mark.anyio
    async def test_names_nobody_before_whatsapp_connects(self):
        assert await GroupNames().of({'g@g.us'}) == {}

    @pytest.mark.anyio
    async def test_leaves_out_a_group_it_cannot_read(self, mock_whatsapp):
        mock_whatsapp.group_metadata.side_effect = RuntimeError('not in 123@g.us')
        names = GroupNames()
        names.connect(mock_whatsapp)

        with capture_logs() as logs:
            named = await names.of({'g@g.us'})

        assert named == {}
        assert [(log['event'], log['error_type']) for log in logs] == [
            ('group_name_unavailable', 'RuntimeError')
        ]
