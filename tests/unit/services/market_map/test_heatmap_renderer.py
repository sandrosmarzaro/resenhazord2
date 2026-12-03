import io
from datetime import date

from PIL import Image

from bot.adapters.broker.reply_ceiling import ReplyCeiling
from bot.data.market_map import DAY, IBOVESPA, SP500
from bot.domain.models.market_map import MarketSnapshot, MarketTile
from bot.domain.services.market_map.change_color import ChangeColor
from bot.domain.services.market_map.heatmap_renderer import HeatmapRenderer

WHITE = (255, 255, 255)
SECTOR_COUNT = 20
SP500_SIZE = 500
MANY_TILES = 2000
CHANGE_SPREAD = 11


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


def _map_colors(image: Image.Image) -> set[tuple[int, int, int]]:
    header = HeatmapRenderer.HEADER_HEIGHT
    return {color for _, color in image.crop((0, header, *image.size)).getcolors(1 << 20)}


class TestRender:
    def test_draws_a_portrait_image_for_a_phone(self):
        image = _image(_snapshot(_tile('PETR4', 12.4, 2.1)))

        assert image.size == (HeatmapRenderer.WIDTH, HeatmapRenderer.HEIGHT)

    def test_paints_a_tile_with_its_change(self):
        image = _image(_snapshot(_tile('PETR4', 12.4, 2.1)))

        corner = image.getpixel((HeatmapRenderer.WIDTH // 2, HeatmapRenderer.HEIGHT - 20))
        assert corner == ChangeColor.of(2.1, DAY.saturation)

    def test_writes_the_ticker_on_a_big_tile(self):
        image = _image(_snapshot(_tile('PETR4', 12.4, 2.1)))

        assert WHITE in _map_colors(image)

    def test_leaves_a_tile_too_small_for_its_ticker_blank(self):
        tiles = [_tile(f'T{i}', 1.0, 0.0) for i in range(MANY_TILES)]

        image = _image(_snapshot(*tiles))

        assert WHITE not in _map_colors(image)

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
