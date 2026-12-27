import pytest

from bot.adapters.whatsapp.announcements import announce, announce_to_person
from bot.domain.exceptions import GatewayTimeoutError


class TestAnnounce:
    @pytest.mark.anyio
    async def test_sends_with_the_id_it_was_given(self, mock_whatsapp):
        assert await announce(mock_whatsapp, '1@g.us', 'Oi', '3EB0A') == '3EB0A'

        mock_whatsapp.send_message.assert_awaited_once_with(
            '1@g.us', {'text': 'Oi'}, {'messageId': '3EB0A'}
        )

    @pytest.mark.anyio
    async def test_nothing_waits_in_the_queue_while_whatsapp_is_away(self, mock_whatsapp):
        mock_whatsapp.group_metadata.side_effect = GatewayTimeoutError('group_metadata')

        with pytest.raises(GatewayTimeoutError):
            await announce(mock_whatsapp, '1@g.us', 'Oi', '3EB0A')

        mock_whatsapp.send_message.assert_not_awaited()


class TestAnnounceToPerson:
    @pytest.mark.anyio
    async def test_sends_in_private(self, mock_whatsapp):
        await announce_to_person(mock_whatsapp, '55@s.whatsapp.net', 'Oi', '3EB0A')

        mock_whatsapp.send_message.assert_awaited_once_with(
            '55@s.whatsapp.net', {'text': 'Oi'}, {'messageId': '3EB0A'}
        )
        mock_whatsapp.group_metadata.assert_not_awaited()
