"""The market map image, cached in memory per market and period."""

from datetime import UTC, datetime
from typing import ClassVar

from bot.data.market_map import MARKET_MAP_TTL, Market, Period
from bot.domain.models.market_map import MarketSnapshot
from bot.domain.services.market_map.heatmap_renderer import HeatmapRenderer
from bot.domain.services.market_map.market_snapshots import MarketSnapshots
from bot.infrastructure.work import Work

type Heatmap = tuple[MarketSnapshot, bytes]


class MarketHeatmap:
    _TTL: ClassVar = MARKET_MAP_TTL
    _cache: ClassVar[dict[tuple[Market, Period], tuple[datetime, Heatmap]]] = {}

    @classmethod
    async def draw(cls, market: Market, period: Period) -> Heatmap:
        cached = cls._cache.get((market, period))
        if cached and datetime.now(UTC) - cached[0] < cls._TTL:
            return cached[1]
        snapshot = await MarketSnapshots.take(market, period)
        heatmap = snapshot, await Work.cpu(HeatmapRenderer.render, snapshot)
        cls._cache[market, period] = (datetime.now(UTC), heatmap)
        return heatmap
