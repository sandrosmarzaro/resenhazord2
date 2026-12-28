import pytest

from bot.adapters.whatsapp.member_standing import group_name, other_id, standing
from bot.domain.models.people.member_session import MemberRole

GROUP = '120363@g.us'
PHONE = '5511999990000@s.whatsapp.net'


class TestGroupName:
    @pytest.mark.anyio
    async def test_is_the_subject_of_the_group(self, mock_whatsapp):
        mock_whatsapp.lookups.group_metadata.return_value = {'subject': 'Resenha'}

        assert await group_name(mock_whatsapp, GROUP) == 'Resenha'
        mock_whatsapp.lookups.group_metadata.assert_awaited_once_with(GROUP)

    @pytest.mark.anyio
    async def test_a_private_chat_has_none(self, mock_whatsapp):
        assert await group_name(mock_whatsapp, PHONE) is None
        mock_whatsapp.lookups.group_metadata.assert_not_awaited()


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
        mock_whatsapp.lookups.group_metadata.return_value = {'participants': [participant]}

        assert await standing(mock_whatsapp, GROUP, PHONE) is expected
        mock_whatsapp.lookups.group_metadata.assert_awaited_once_with(GROUP)

    @pytest.mark.anyio
    async def test_ignores_the_device_in_the_session(self, mock_whatsapp):
        mock_whatsapp.lookups.group_metadata.return_value = {'participants': [{'id': PHONE}]}

        found = await standing(mock_whatsapp, GROUP, '5511999990000:3@s.whatsapp.net')

        assert found is MemberRole.MEMBER


class TestOtherId:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('person', 'expected'),
        [(PHONE, '77@lid'), ('77@lid', PHONE), ('88@lid', None)],
        ids=['from the phone', 'from the lid', 'someone else'],
    )
    async def test_is_the_other_form_in_the_group(self, mock_whatsapp, person, expected):
        entry = {'id': '77@lid', 'phoneNumber': PHONE}
        mock_whatsapp.lookups.group_metadata.return_value = {'participants': [entry]}

        assert await other_id(mock_whatsapp, GROUP, person) == expected
