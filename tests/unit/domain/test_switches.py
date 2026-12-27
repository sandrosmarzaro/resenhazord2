import pytest

from bot.domain.models.chats.switches import Flag, Switches
from bot.domain.models.command.config import Platform

EVERYWHERE = Flag('short', enabled=False, reason='YouTube fora do ar.')
ON_DISCORD = Flag('short', enabled=False, platform=Platform.DISCORD)


class TestOff:
    @pytest.mark.parametrize('platform', ['whatsapp', 'discord', 'telegram'])
    def test_a_flag_for_all_covers_each_platform(self, platform):
        assert Switches((EVERYWHERE,)).off('short', platform) == EVERYWHERE

    def test_a_flag_of_one_platform_leaves_the_others_alone(self):
        switches = Switches((ON_DISCORD,))

        assert switches.off('short', 'discord') == ON_DISCORD
        assert switches.off('short', 'whatsapp') is None

    def test_off_wins_over_on(self):
        on_everywhere = Flag('short', enabled=True)

        assert Switches((on_everywhere, ON_DISCORD)).off('short', 'discord') == ON_DISCORD

    def test_another_command_stays_on(self):
        assert Switches((EVERYWHERE,)).off('menu', 'whatsapp') is None
