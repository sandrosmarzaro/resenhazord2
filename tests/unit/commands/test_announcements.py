import pytest

from bot.domain.commands.announcements import AnnouncementsCommand
from tests.factories.command_data import GroupCommandDataFactory


class TestRun:
    @pytest.mark.anyio
    async def test_says_how_to_turn_them_off(self):
        messages = await AnnouncementsCommand().run(GroupCommandDataFactory.build(text=',avisos'))

        assert ',config off avisos' in messages[0].content.text
