import pytest

from bot.data.info.market_map import CHANGE_COLORS
from bot.domain.services.market_map.change_color import ChangeColor


class TestOf:
    def test_an_unchanged_paper_is_neutral(self):
        assert ChangeColor.of(0, 3) == CHANGE_COLORS[3]

    @pytest.mark.parametrize('change', [3, 12.5])
    def test_saturates_on_the_rise(self, change):
        assert ChangeColor.of(change, 3) == CHANGE_COLORS[-1]

    @pytest.mark.parametrize('change', [-3, -40])
    def test_saturates_on_the_fall(self, change):
        assert ChangeColor.of(change, 3) == CHANGE_COLORS[0]

    def test_blends_between_two_stops(self):
        assert ChangeColor.of(0.5, 3) == (59, 94, 81)

    def test_a_wider_period_saturates_later(self):
        assert ChangeColor.of(2, 6) == CHANGE_COLORS[4]
