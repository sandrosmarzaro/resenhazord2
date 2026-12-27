"""Draws a market snapshot as a phone-sized heatmap: sectors, then companies, by weight."""

import io
from collections import defaultdict
from functools import cache
from typing import ClassVar

from PIL import Image, ImageDraw, ImageFont

from bot.data.info.heatmap_layout import (
    BACKGROUND,
    CHANGE_SCALE,
    EXTREMES_SIZE,
    EXTREMES_Y,
    HEADER_HEIGHT,
    HEADER_SATURATION,
    LABEL_MARGIN,
    LABEL_PADDING,
    MARGIN,
    PAIR_SIZES,
    SECTOR_GAP,
    SECTOR_INDENT,
    SECTOR_SIZES,
    SECTOR_STRIP,
    SECTOR_STRIPS_TO_LABEL,
    SECTOR_TEXT,
    TEXT,
    TICKER_SIZES,
    TILE_GAP,
    TITLE_SIZE,
    TITLE_Y,
)
from bot.data.info.market_map import Rgb
from bot.domain.models.market_map import MarketSnapshot, MarketTile, Rect
from bot.domain.services.football_field.field_config import FontConfig, load_font
from bot.domain.services.market_map.change_color import ChangeColor
from bot.domain.services.market_map.squarified import Squarified
from bot.domain.services.market_map.text_fit import Lines, TextFit, TextLine
from bot.domain.shared.text import signed_percent


class HeatmapRenderer:
    WIDTH: ClassVar[int] = 1080
    HEIGHT: ClassVar[int] = 1920
    _FONTS: ClassVar[FontConfig] = FontConfig()

    def __init__(self, snapshot: MarketSnapshot) -> None:
        self._snapshot = snapshot
        self._canvas = Image.new('RGB', (self.WIDTH, self.HEIGHT), BACKGROUND)
        self._draw = ImageDraw.Draw(self._canvas)

    @classmethod
    def render(cls, snapshot: MarketSnapshot) -> bytes:
        renderer = cls(snapshot)
        renderer._header()
        sectors: dict[str, list[MarketTile]] = defaultdict(list)
        for tile in snapshot.tiles:
            sectors[tile.sector].append(tile)
        frame = Rect(
            MARGIN,
            HEADER_HEIGHT,
            cls.WIDTH - 2 * MARGIN,
            cls.HEIGHT - HEADER_HEIGHT - MARGIN,
        )
        weights = [sum(tile.weight for tile in tiles) for tiles in sectors.values()]
        for tiles, rect in zip(sectors.values(), Squarified.layout(weights, frame), strict=True):
            renderer._sector(tiles, rect.inset(SECTOR_GAP))
        output = io.BytesIO()
        # optimize shaves 2% off a 1080x1920 map and costs six times the encode.
        renderer._canvas.save(output, format='PNG')
        return output.getvalue()

    def _header(self) -> None:
        snapshot = self._snapshot
        rise, fall = snapshot.extremes()
        title = self._font(self._FONTS.bold_paths, TITLE_SIZE)
        small = self._font(self._FONTS.bold_paths, EXTREMES_SIZE)
        left, right = MARGIN, self.WIDTH - MARGIN
        name = f'{snapshot.market.name} · {snapshot.period.label}'
        self._draw.text((left, TITLE_Y), name, font=title, fill=TEXT)
        changes = (
            ((right, TITLE_Y), 'ra', '', snapshot.index_change, title),
            ((left, EXTREMES_Y), 'la', f'▲ {rise.ticker} ', rise.change, small),
            ((right, EXTREMES_Y), 'ra', f'▼ {fall.ticker} ', fall.change, small),
        )
        for origin, anchor, prefix, change, font in changes:
            text = f'{prefix}{signed_percent(change)}'
            color = ChangeColor.of(change, HEADER_SATURATION)
            self._draw.text(origin, text, font=font, fill=color, anchor=anchor)

    def _sector(self, tiles: list[MarketTile], rect: Rect) -> None:
        if rect.height > SECTOR_STRIPS_TO_LABEL * SECTOR_STRIP:
            self._sector_name(tiles[0].sector.upper(), rect)
            strip = SECTOR_STRIP
            rect = Rect(rect.x, rect.y + strip, rect.width, rect.height - strip)
        layout = Squarified.layout([tile.weight for tile in tiles], rect)
        for tile, area in zip(tiles, layout, strict=True):
            self._tile(tile, area.inset(TILE_GAP))

    def _sector_name(self, name: str, rect: Rect) -> None:
        indent = SECTOR_INDENT
        box = Rect(rect.x + indent, rect.y, rect.width - 2 * indent, SECTOR_STRIP)
        origin = (box.x, rect.y + SECTOR_STRIP / 2)
        fit = TextFit(self._draw, box)
        smallest = SECTOR_SIZES[0]
        lines = fit.largest(
            lambda size: (TextLine(origin, name, self._bold(size), 'lm'),), SECTOR_SIZES
        ) or fit.cut(TextLine(origin, name, self._bold(smallest), 'lm'))
        self._write(lines, SECTOR_TEXT)

    def _tile(self, tile: MarketTile, rect: Rect) -> None:
        color = ChangeColor.of(tile.change, self._snapshot.period.saturation)
        left, top = round(rect.x), round(rect.y)
        right = max(round(rect.x + rect.width) - 1, left)
        bottom = max(round(rect.y + rect.height) - 1, top)
        self._draw.rectangle((left, top, right, bottom), fill=color)
        center = (rect.x + rect.width / 2, rect.y + rect.height / 2)
        change = signed_percent(tile.change)
        margin = max(int(min(rect.width, rect.height) * LABEL_MARGIN), LABEL_PADDING)
        fit = TextFit(self._draw, rect.inset(margin))
        lines = fit.largest(
            lambda size: (
                TextLine(center, tile.ticker, self._bold(size), 'md'),
                TextLine(center, change, self._regular(int(size * CHANGE_SCALE)), 'ma'),
            ),
            PAIR_SIZES,
        ) or fit.largest(
            lambda size: (TextLine(center, tile.ticker, self._bold(size), 'mm'),),
            TICKER_SIZES,
        )
        self._write(lines, TEXT)

    def _write(self, lines: Lines, color: Rgb) -> None:
        for line in lines:
            self._draw.text(line.origin, line.text, font=line.font, fill=color, anchor=line.anchor)

    def _bold(self, size: int) -> ImageFont.FreeTypeFont:
        return self._font(self._FONTS.bold_paths, size)

    def _regular(self, size: int) -> ImageFont.FreeTypeFont:
        return self._font(self._FONTS.paths, size)

    @staticmethod
    @cache
    def _font(paths: tuple[str, ...], size: int) -> ImageFont.FreeTypeFont:
        return load_font(paths, size)
