from PIL import Image, ImageDraw

from bot.domain.models.market_map import Rect
from bot.domain.services.football_field.field_config import FontConfig, load_font
from bot.domain.services.market_map.text_fit import TextFit, TextLine

BOX = Rect(10, 10, 60, 22)
ORIGIN = (10, 21)
SIZES = range(9, 61)
TOO_BIG = range(80, 100)
LONG_NAME = 'SERVIÇOS COMERCIAIS'
NARROW = Rect(10, 10, 4, 22)
CUT_SIZE = 11


def _draw() -> ImageDraw.ImageDraw:
    return ImageDraw.Draw(Image.new('RGB', (100, 100)))


def _line(text: str, size: int) -> TextLine:
    return TextLine(ORIGIN, text, load_font(FontConfig().bold_paths, size), 'lm')


def _inside(line: TextLine) -> bool:
    left, top, right, bottom = _draw().textbbox(
        line.origin, line.text, font=line.font, anchor=line.anchor
    )
    return (
        BOX.x <= left
        and BOX.y <= top
        and right <= BOX.x + BOX.width
        and bottom <= BOX.y + BOX.height
    )


class TestLargest:
    def test_picks_the_largest_size_whose_text_stays_inside(self):
        (line,) = TextFit(_draw(), BOX).largest(lambda size: (_line('PETR4', size),), SIZES)

        bigger = _line('PETR4', int(line.font.size) + 1)
        assert (_inside(line), _inside(bigger)) == (True, False)

    def test_gives_nothing_when_even_the_smallest_size_overflows(self):
        lines = TextFit(_draw(), BOX).largest(lambda size: (_line('PETR4', size),), TOO_BIG)

        assert lines == ()


class TestCut:
    def test_cuts_the_text_with_an_ellipsis_where_it_fits(self):
        (line,) = TextFit(_draw(), BOX).cut(_line(LONG_NAME, CUT_SIZE))

        prefix = line.text.removesuffix('…')
        longer = _line(f'{LONG_NAME[: len(prefix) + 1]}…', CUT_SIZE)
        assert (line.text.endswith('…'), _inside(line), _inside(longer)) == (True, True, False)

    def test_gives_nothing_when_not_even_one_letter_fits(self):
        lines = TextFit(_draw(), NARROW).cut(_line(LONG_NAME, CUT_SIZE))

        assert lines == ()
