import io
from datetime import date

from PIL import Image, ImageChops

from bot.adapters.broker.reply_ceiling import ReplyCeiling
from bot.data.info.market_map import DAY, IBOVESPA, SP500
from bot.domain.models.market_map import MarketSnapshot, MarketTile
from bot.domain.services.market_map.change_color import ChangeColor
from bot.domain.services.market_map.heatmap_renderer import HeatmapRenderer

PHONE_SCREEN = (1080, 1920)
SECTOR_COUNT = 20
SP500_SIZE = 500
CHANGE_SPREAD = 11
# Weights next to a whole-map tile of weight 1 that leave a full-width tile this tall.
SHORT_TILE_SHARE = 0.0138
SLIVER_SHARE = 0.0063
# The bottom band shared by a wide sector and one about 60 px wide.
WIDE_SECTOR_SHARE = 0.0686
NARROW_SECTOR_SHARE = 0.0044
LONG_SECTOR_NAME = 'Serviços Comerciais'
HEADER_PROBE = 20
# Text is white or light grey, every tile and the background have a darker channel.
TEXT_LEVEL = 200
HEADER_LEVEL = 100


def _tile(ticker: str, weight: float, change: float, sector: str = 'Financeiro') -> MarketTile:
    return MarketTile(ticker, ticker, sector, weight, change)


def _snapshot(*tiles: MarketTile, market=IBOVESPA) -> MarketSnapshot:
    return MarketSnapshot(
        market=market,
        period=DAY,
        index_change=-1.15,
        live=True,
        session=date(2026, 12, 2),
        tiles=tiles,
        missing=(),
    )


def _image(snapshot: MarketSnapshot) -> Image.Image:
    return Image.open(io.BytesIO(HeatmapRenderer.render(snapshot))).convert('RGB')


def _darkest_channel(image: Image.Image) -> Image.Image:
    red, green, blue = image.split()
    return ImageChops.darker(ImageChops.darker(red, green), blue)


def _box_of(image: Image.Image, color: tuple[int, int, int]) -> tuple[int, int, int, int]:
    difference = ImageChops.difference(image, Image.new('RGB', image.size, color))
    red, green, blue = difference.split()
    distance = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    return distance.point(lambda value: 255 * (value == 0)).getbbox()


def _text_lines(image: Image.Image, box: tuple[int, int, int, int], level: int) -> int:
    ink = _darkest_channel(image.crop(box)).point(lambda value: 255 * (value > level))
    rows = [ink.crop((0, y, ink.width, y + 1)).getbbox() is not None for y in range(ink.height)]
    return sum(1 for above, row in zip([False, *rows], rows, strict=False) if row and not above)


def _labels_of_a_tile_under_a_big_one(share: float) -> int:
    image = _image(_snapshot(_tile('BIG3', 1.0, 0.0), _tile('MID3', share, 2.1, sector='Saúde')))

    return _text_lines(image, _box_of(image, ChangeColor.of(2.1, DAY.saturation)), TEXT_LEVEL)


class TestRender:
    def test_draws_a_portrait_image_the_size_of_a_phone_screen(self):
        image = _image(_snapshot(_tile('PETR4', 12.4, 2.1)))

        assert image.size == PHONE_SCREEN

    def test_paints_a_tile_with_its_change(self):
        image = _image(_snapshot(_tile('PETR4', 12.4, 2.1)))

        corner = image.getpixel((HeatmapRenderer.WIDTH // 2, HeatmapRenderer.HEIGHT - 20))
        assert corner == ChangeColor.of(2.1, DAY.saturation)

    def test_writes_the_ticker_and_the_change_on_a_big_tile(self):
        image = _image(_snapshot(_tile('PETR4', 12.4, 2.1)))

        lines = _text_lines(image, _box_of(image, ChangeColor.of(2.1, DAY.saturation)), TEXT_LEVEL)
        assert lines == 2

    def test_writes_only_the_ticker_on_a_tile_too_short_for_the_change(self):
        assert _labels_of_a_tile_under_a_big_one(SHORT_TILE_SHARE) == 1

    def test_leaves_a_tile_too_small_for_its_ticker_blank(self):
        assert _labels_of_a_tile_under_a_big_one(SLIVER_SHARE) == 0

    def test_cuts_a_sector_name_too_long_for_its_block(self):
        image = _image(
            _snapshot(
                _tile('BIG3', 1.0, 0.0),
                _tile('WIDE3', WIDE_SECTOR_SHARE, 0.0, sector='Saúde'),
                _tile('THIN3', NARROW_SECTOR_SHARE, -2.1, sector=LONG_SECTOR_NAME),
            )
        )

        left, top, right, _ = _box_of(image, ChangeColor.of(-2.1, DAY.saturation))
        assert _text_lines(image, (left, top - HEADER_PROBE, right, top), HEADER_LEVEL) == 1

    def test_draws_a_sector_too_thin_for_its_name(self):
        image = _image(
            _snapshot(_tile('PETR4', 12.4, 2.1), _tile('TINY3', 1e-6, -1.0, sector='Diversos'))
        )

        assert image.size == (HeatmapRenderer.WIDTH, HeatmapRenderer.HEIGHT)

    def test_a_full_sp500_fits_the_inline_reply(self):
        tiles = [
            _tile(f'T{i}', 1 / (i + 1), i % CHANGE_SPREAD - 5, sector=f'S{i % SECTOR_COUNT}')
            for i in range(SP500_SIZE)
        ]

        image = HeatmapRenderer.render(_snapshot(*tiles, market=SP500))

        assert len(image) < ReplyCeiling.REFERENCE_FROM_BYTES
