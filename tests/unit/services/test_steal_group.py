from typing import ClassVar

import httpx
import pytest

from bot.composition.whatsapp import steal_group
from bot.domain.services.group.steal_group import StealGroupService
from bot.settings import Settings


def _group_event(action='promote', participants=None):
    return {
        'id': 'target@g.us',
        'action': action,
        'participants': participants or [{'id': 'bot@s.whatsapp.net'}],
    }


def _metadata(*, participants=None, owner='someone_else@s.whatsapp.net'):
    return {
        'participants': participants
        or [
            {'id': 'bot@s.whatsapp.net', 'admin': 'superadmin'},
            {'id': 'admin1@s.whatsapp.net', 'admin': 'admin'},
            {'id': 'member@s.whatsapp.net'},
        ],
        'ownerPn': owner,
        'subject': 'Target Group',
        'desc': 'A group',
    }


@pytest.fixture
def service(mock_whatsapp):
    return steal_group(
        mock_whatsapp,
        Settings.model_construct(resenhazord2_jid='bot@s.whatsapp.net', resenha_jid='resenha@g.us'),
    )


@pytest.fixture
def colony_collection(mock_mongodb_collection):
    collection = mock_mongodb_collection('colonias')
    collection.find_one_and_update.return_value = {'number': 1}
    return collection


@pytest.fixture
def loremflickr_route(respx_mock):
    return respx_mock.get(url__startswith=StealGroupService.LOREMFLICKR_URL).mock(
        return_value=httpx.Response(200, content=b'image-data')
    )


class TestIgnoredActions:
    @pytest.mark.anyio
    async def test_ignores_non_promote(self, service, mock_whatsapp):
        await service.run(_group_event(action='demote'))

        mock_whatsapp.lookups.group_metadata.assert_not_called()

    @pytest.mark.anyio
    async def test_ignores_other_participant_promoted(self, service, mock_whatsapp):
        await service.run(_group_event(participants=[{'id': 'other@s.whatsapp.net'}]))

        mock_whatsapp.lookups.group_metadata.assert_not_called()


class TestOwnerIsAdmin:
    @pytest.mark.anyio
    async def test_skips_if_owner_is_admin(self, service, mock_whatsapp):
        mock_whatsapp.lookups.group_metadata.return_value = _metadata(
            participants=[
                {'id': 'bot@s.whatsapp.net', 'admin': 'superadmin'},
                {'id': 'owner@s.whatsapp.net', 'admin': 'admin'},
            ],
            owner='owner@s.whatsapp.net',
        )

        await service.run(_group_event())

        mock_whatsapp.actions.group_participants_update.assert_not_called()


class TestStealExecution:
    GROUP_JID = 'target@g.us'
    RESENHA_JID = 'resenha@g.us'

    @pytest.mark.anyio
    async def test_demotes_admins_and_renames(
        self, service, mock_whatsapp, colony_collection, loremflickr_route
    ):
        mock_whatsapp.lookups.group_metadata.return_value = _metadata()

        await service.run(_group_event())

        mock_whatsapp.actions.group_participants_update.assert_called_once_with(
            self.GROUP_JID, ['admin1@s.whatsapp.net'], 'demote'
        )
        mock_whatsapp.profile.group_update_subject.assert_called_once_with(
            self.GROUP_JID, 'Colônia da Resenha I 🐮🎣🍆'
        )
        mock_whatsapp.actions.send_message.assert_called_once()
        call_args = mock_whatsapp.actions.send_message.call_args
        assert call_args[0][0] == self.RESENHA_JID
        assert 'Colônia obtida!' in call_args[0][1]['text']
        assert 'Target Group' in call_args[0][1]['text']
        mock_whatsapp.profile.group_update_description.assert_called_once()
        mock_whatsapp.profile.update_profile_picture.assert_called_once_with(
            self.GROUP_JID, b'image-data'
        )

    @pytest.mark.anyio
    async def test_roman_numeral_increments(
        self, service, mock_whatsapp, colony_collection, loremflickr_route
    ):
        mock_whatsapp.lookups.group_metadata.return_value = _metadata(
            participants=[{'id': 'bot@s.whatsapp.net', 'admin': 'superadmin'}],
            owner='',
        )
        colony_collection.find_one_and_update.return_value = {'number': 42}

        await service.run(_group_event())

        subject_call = mock_whatsapp.profile.group_update_subject.call_args[0][1]
        assert 'XLII' in subject_call

    @pytest.mark.anyio
    async def test_counts_each_group_once(self, service, mock_whatsapp, loremflickr_route, mocker):
        mock_whatsapp.lookups.group_metadata.return_value = _metadata()
        increment = mocker.patch.object(service._colonies, 'increment', return_value=1)

        await service.run(_group_event())

        increment.assert_called_once_with(self.GROUP_JID)

    @pytest.mark.anyio
    async def test_error_does_not_propagate(self, service, mock_whatsapp):
        mock_whatsapp.lookups.group_metadata.side_effect = RuntimeError('network error')

        # Should not raise
        await service.run(_group_event())


class TestLidAddressedGroup:
    BOT_PARTICIPANT: ClassVar[dict] = {
        'id': 'bot-lid@lid',
        'phoneNumber': 'bot@s.whatsapp.net',
        'admin': None,
    }

    @staticmethod
    def _lid_metadata(*, owner='someone_else@s.whatsapp.net'):
        return _metadata(
            participants=[
                {'id': 'bot-lid@lid', 'phoneNumber': 'bot@s.whatsapp.net', 'admin': 'admin'},
                {'id': 'admin-lid@lid', 'phoneNumber': 'admin1@s.whatsapp.net', 'admin': 'admin'},
                {'id': 'member-lid@lid', 'phoneNumber': 'member@s.whatsapp.net'},
            ],
            owner=owner,
        )

    @pytest.mark.anyio
    async def test_demotes_other_admins_when_bot_promoted(
        self, service, mock_whatsapp, colony_collection, loremflickr_route
    ):
        mock_whatsapp.lookups.group_metadata.return_value = self._lid_metadata()

        await service.run(_group_event(participants=[self.BOT_PARTICIPANT]))

        mock_whatsapp.actions.group_participants_update.assert_called_once_with(
            'target@g.us', ['admin-lid@lid'], 'demote'
        )

    @pytest.mark.anyio
    async def test_skips_when_owner_is_admin(self, service, mock_whatsapp):
        mock_whatsapp.lookups.group_metadata.return_value = self._lid_metadata(
            owner='admin1@s.whatsapp.net'
        )

        await service.run(_group_event(participants=[self.BOT_PARTICIPANT]))

        mock_whatsapp.actions.group_participants_update.assert_not_called()
