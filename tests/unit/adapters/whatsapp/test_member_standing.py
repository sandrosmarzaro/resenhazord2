import pytest

from bot.adapters.whatsapp.member_standing import standing
from bot.domain.models.member_session import MemberRole

GROUP = '120363@g.us'
PHONE = '5511999990000@s.whatsapp.net'


class TestStanding:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('participant', 'expected'),
        [
            ({'id': PHONE, 'admin': 'superadmin'}, MemberRole.ADMIN),
            ({'id': PHONE, 'admin': None}, MemberRole.MEMBER),
            ({'id': '77@lid', 'phoneNumber': PHONE, 'admin': 'admin'}, MemberRole.ADMIN),
            ({'id': '77@lid', 'admin': 'admin'}, None),
        ],
        ids=['admin', 'member', 'listed by lid', 'someone else'],
    )
    async def test_finds_the_person_among_the_participants(
        self, mock_whatsapp, participant, expected
    ):
        mock_whatsapp.group_metadata.return_value = {'participants': [participant]}

        assert await standing(mock_whatsapp, GROUP, PHONE) is expected
        mock_whatsapp.group_metadata.assert_awaited_once_with(GROUP)

    @pytest.mark.anyio
    async def test_ignores_the_device_in_the_session(self, mock_whatsapp):
        mock_whatsapp.group_metadata.return_value = {'participants': [{'id': PHONE}]}

        found = await standing(mock_whatsapp, GROUP, '5511999990000:3@s.whatsapp.net')

        assert found is MemberRole.MEMBER
