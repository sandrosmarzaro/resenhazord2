import itertools
import math

import pytest

from bot.domain.models.market_map import Rect
from bot.domain.services.market_map.squarified import Squarified

# The example in Bruls, Huizing and van Wijk's squarified treemaps paper.
_PAPER_WEIGHTS = [6.0, 6.0, 4.0, 3.0, 2.0, 2.0, 1.0]
_PAPER_FRAME = Rect(0, 0, 6, 4)


def _overlap(first: Rect, second: Rect) -> float:
    width = min(first.x + first.width, second.x + second.width) - max(first.x, second.x)
    height = min(first.y + first.height, second.y + second.height) - max(first.y, second.y)
    return max(width, 0) * max(height, 0)


class TestLayout:
    def test_stacks_the_two_biggest_in_the_first_column(self):
        rects = Squarified.layout(_PAPER_WEIGHTS, _PAPER_FRAME)

        assert rects[:2] == [Rect(0, 0, 3, 2), Rect(0, 2, 3, 2)]

    def test_gives_each_weight_its_share_of_the_frame(self):
        rects = Squarified.layout(_PAPER_WEIGHTS, _PAPER_FRAME)

        areas = [rect.width * rect.height for rect in rects]
        assert areas == pytest.approx(_PAPER_WEIGHTS)

    def test_tiles_never_overlap(self):
        rects = Squarified.layout(_PAPER_WEIGHTS, _PAPER_FRAME)

        overlaps = [_overlap(a, b) for a, b in itertools.combinations(rects, 2)]
        assert max(overlaps) == pytest.approx(0)

    def test_keeps_the_input_order(self):
        rects = Squarified.layout([1.0, 3.0], Rect(10, 20, 4, 1))

        assert rects == [Rect(13, 20, 1, 1), Rect(10, 20, 3, 1)]

    def test_lays_a_row_along_a_wide_remainder(self):
        rects = Squarified.layout([1.0, 1.0, 1.0, 1.0], Rect(0, 0, 4, 1))

        assert [rect.x for rect in rects] == pytest.approx([0, 1, 2, 3])

    def test_keeps_tiles_close_to_square(self):
        rects = Squarified.layout([1.0] * 16, Rect(0, 0, 4, 4))

        ratios = [max(r.width / r.height, r.height / r.width) for r in rects]
        assert max(ratios) == pytest.approx(1)

    def test_returns_nothing_without_weight(self):
        assert Squarified.layout([], Rect(0, 0, 4, 4)) == []

    def test_squeezes_every_weight_into_a_frame_without_area(self):
        frame = Rect(5, 5, 0, 4)

        assert Squarified.layout([2.0, 1.0], frame) == [frame, frame]


class TestRectInset:
    def test_shrinks_every_side(self):
        assert Rect(10, 10, 20, 30).inset(2) == Rect(12, 12, 16, 26)

    def test_never_goes_negative(self):
        rect = Rect(0, 0, 3, 3).inset(2)

        assert (rect.width, rect.height) == (0, 0)


class TestRectArea:
    def test_multiplies_the_sides(self):
        assert math.isclose(Rect(0, 0, 3, 2).area, 6)
