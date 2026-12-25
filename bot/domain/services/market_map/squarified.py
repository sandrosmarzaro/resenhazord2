"""Squarified treemap (Bruls, Huizing and van Wijk, 2000).

Weights go in from the biggest, each row along the frame's short side grows while
that keeps its worst aspect ratio down, and the next row takes what is left.
"""

from collections.abc import Sequence

from bot.domain.models.market_map import Rect


class Squarified:
    @classmethod
    def layout(cls, weights: Sequence[float], frame: Rect) -> list[Rect]:
        total = sum(weights)
        # A sector squeezed to a sliver still owes one rect per tile, each too small to see.
        if not (total and frame.area):
            return [frame] * len(weights)
        order = sorted(range(len(weights)), key=lambda i: weights[i], reverse=True)
        areas = [weights[i] * frame.area / total for i in order]
        placed: list[Rect] = []
        row: list[float] = []
        for area in areas:
            side = min(frame.width, frame.height)
            if row and cls._worst([*row, area], side) > cls._worst(row, side):
                frame = cls._place(row, frame, placed)
                row = []
            row.append(area)
        cls._place(row, frame, placed)
        rects: list[Rect] = [frame] * len(weights)
        for index, rect in zip(order, placed, strict=True):
            rects[index] = rect
        return rects

    @staticmethod
    def _worst(row: list[float], side: float) -> float:
        total = sum(row)
        ratios = [side * side * area / total**2 for area in row]
        return max(max(ratio, 1 / ratio) for ratio in ratios)

    @staticmethod
    def _place(row: list[float], frame: Rect, placed: list[Rect]) -> Rect:
        thickness = sum(row) / min(frame.width, frame.height)
        offset = 0.0
        if frame.width >= frame.height:
            for area in row:
                placed.append(Rect(frame.x, frame.y + offset, thickness, area / thickness))
                offset += area / thickness
            return Rect(frame.x + thickness, frame.y, frame.width - thickness, frame.height)
        for area in row:
            placed.append(Rect(frame.x + offset, frame.y, area / thickness, thickness))
            offset += area / thickness
        return Rect(frame.x, frame.y + thickness, frame.width, frame.height - thickness)
