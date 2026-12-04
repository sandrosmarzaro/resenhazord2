"""Fits text in a box by its real ink box: the largest font size, then the longest cut."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import ClassVar

from PIL import ImageDraw, ImageFont

from bot.domain.models.market_map import Rect


@dataclass(frozen=True)
class TextLine:
    origin: tuple[float, float]
    text: str
    font: ImageFont.FreeTypeFont
    anchor: str


type Lines = tuple[TextLine, ...]


class TextFit:
    _ELLIPSIS: ClassVar[str] = '…'

    def __init__(self, draw: ImageDraw.ImageDraw, box: Rect) -> None:
        self._draw = draw
        self._box = box

    def largest(self, layout: Callable[[int], Lines], options: range) -> Lines:
        # Text grows with each option, so a binary search finds the last one that fits.
        best: Lines = ()
        low, high = 0, len(options) - 1
        while low <= high:
            middle = (low + high) // 2
            lines = layout(options[middle])
            if all(self._inside(line) for line in lines):
                best, low = lines, middle + 1
            else:
                high = middle - 1
        return best

    def cut(self, line: TextLine) -> Lines:
        def shortened(length: int) -> Lines:
            return (replace(line, text=f'{line.text[:length].rstrip()}{self._ELLIPSIS}'),)

        return self.largest(shortened, range(1, len(line.text)))

    def _inside(self, line: TextLine) -> bool:
        left, top, right, bottom = self._draw.textbbox(
            line.origin, line.text, font=line.font, anchor=line.anchor
        )
        box = self._box
        return (
            box.x <= left
            and box.y <= top
            and right <= box.x + box.width
            and bottom <= box.y + box.height
        )
