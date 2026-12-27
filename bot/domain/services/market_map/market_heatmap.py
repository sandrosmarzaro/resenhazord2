"""The market map image, cached in memory per market and period."""

from datetime import UTC, datetime
from typing import ClassVar

from bot.data.info.market_map import MARKET_MAP_TTL, Market, Period
from bot.domain.models.market_map import MarketSnapshot
from bot.domain.services.market_map.heatmap_renderer import HeatmapRenderer
from bot.domain.services.market_map.market_snapshots import MarketSnapshots
from bot.domain.shared.work import Work

type Heatmap = tuple[MarketSnapshot, bytes]


class MarketHeatmap:
    _TTL: ClassVar = MARKET_MAP_TTL

    def __init__(self, market_snapshots: MarketSnapshots) -> None:
        self._market_snapshots = market_snapshots
        self._cache: dict[tuple[Market, Period], tuple[datetime, Heatmap]] = {}

    async def draw(self, market: Market, period: Period) -> Heatmap:
        cached = self._cache.get((market, period))
        if cached and datetime.now(UTC) - cached[0] < self._TTL:
            return cached[1]
        snapshot = await self._market_snapshots.take(market, period)
        heatmap = snapshot, await Work.cpu(HeatmapRenderer.render, snapshot)
        self._cache[market, period] = (datetime.now(UTC), heatmap)
        return heatmap
