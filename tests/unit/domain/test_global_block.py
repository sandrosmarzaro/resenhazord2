from uuid import UUID

import pytest

from bot.domain.models.command.config import Platform
from bot.domain.models.people.global_block import BlockKind, GlobalBlock
from tests.factories.command_data import GroupCommandDataFactory, PrivateCommandDataFactory

PHONE, LID, GROUP = '5511999990000@s.whatsapp.net', '123@lid', '1@g.us'


def block(kind: BlockKind, native_id: str, alt_id=None, platform=Platform.WHATSAPP) -> GlobalBlock:
    return GlobalBlock(UUID(int=1), platform, kind, native_id, alt_id)


class TestPerson:
    @pytest.mark.parametrize(
        ('sender', 'participant'), [(PHONE, LID), (PHONE, None), (LID, None), (LID, LID)]
    )
    def test_is_known_by_either_id_in_any_group(self, sender, participant):
        data = GroupCommandDataFactory(sender_jid=sender, participant=participant)

        assert block(BlockKind.PERSON, PHONE, LID).covers(data)

    def test_is_known_by_the_participant_alone(self):
        data = GroupCommandDataFactory(sender_jid=PHONE, participant=LID)

        assert block(BlockKind.PERSON, LID).covers(data)

    def test_is_ignored_in_private_too(self):
        data = PrivateCommandDataFactory(jid=PHONE, sender_jid=PHONE, participant=None)

        assert block(BlockKind.PERSON, PHONE).covers(data)

    def test_others_are_heard(self):
        data = GroupCommandDataFactory(sender_jid='55@s.whatsapp.net', participant=None)

        assert not block(BlockKind.PERSON, PHONE).covers(data)

    def test_the_same_number_in_another_platform_is_someone_else(self):
        blocked = block(BlockKind.PERSON, 'discord:42', platform=Platform.DISCORD)
        same, other = (
            GroupCommandDataFactory(sender_jid='42', participant=None, platform=platform)
            for platform in ('discord', 'telegram')
        )

        assert blocked.covers(same)
        assert not blocked.covers(other)


class TestGroup:
    def test_everyone_in_it_is_ignored(self):
        assert block(BlockKind.GROUP, GROUP).covers(GroupCommandDataFactory(jid=GROUP))
        assert not block(BlockKind.GROUP, GROUP).covers(GroupCommandDataFactory(jid='2@g.us'))
