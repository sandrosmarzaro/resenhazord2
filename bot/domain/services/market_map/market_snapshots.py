"""One market's tiles for a period: TradingView's quotes, sized and grouped per market."""

import asyncio
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import replace

import structlog

from bot.data.info.market_map import MARKET_MAP_UNAVAILABLE, TRADINGVIEW_SECTORS, Market, Period
from bot.domain.exceptions import ExternalServiceError
from bot.domain.models.market_map import B3Paper, MarketScan, MarketSnapshot, MarketTile
from bot.domain.services.market_map.b3_portfolio import B3Portfolio
from bot.domain.services.market_map.tradingview_scanner import TradingViewScanner

logger = structlog.get_logger()

type Listing = tuple[MarketTile, float]


class MarketSnapshots:
    def __init__(self, b3_portfolio: B3Portfolio, trading_view_scanner: TradingViewScanner) -> None:
        self._b3_portfolio = b3_portfolio
        self._trading_view_scanner = trading_view_scanner

    async def take(self, market: Market, period: Period) -> MarketSnapshot:
        if market.b3_index:
            scan, papers = await asyncio.gather(
                self._trading_view_scanner.scan(market, period),
                self._b3_portfolio.papers(market.b3_index),
            )
            tiles, missing = self._b3_weighted(scan, papers)
        else:
            scan = await self._trading_view_scanner.scan(market, period)
            tiles, missing = self._cap_weighted(scan)
        # The caption names them too, but the log is what the nightly contract run reads.
        if missing:
            logger.warning(
                'upstream_failed', upstream='tradingview', market=market.name, missing=list(missing)
            )
        if not tiles:
            raise ExternalServiceError(MARKET_MAP_UNAVAILABLE, detail='no tile to draw')
        return MarketSnapshot(
            market=market,
            period=period,
            index_change=scan.index_change,
            live=scan.live,
            session=scan.session,
            tiles=tiles,
            missing=missing,
        )

    @classmethod
    def _b3_weighted(
        cls, scan: MarketScan, papers: tuple[B3Paper, ...]
    ) -> tuple[tuple[MarketTile, ...], tuple[str, ...]]:
        listings: list[Listing] = []
        missing: list[str] = []
        for paper in papers:
            quote = scan.quotes.get(paper.ticker)
            if quote is None or quote.change is None:
                missing.append(paper.ticker)
                continue
            tile = MarketTile(paper.ticker, paper.company, paper.sector, paper.weight, quote.change)
            listings.append((tile, quote.traded))
        # Each share class has its own weight in the index, so a company's is their sum.
        return cls._merge(listings, sum), tuple(sorted(missing))

    @classmethod
    def _cap_weighted(cls, scan: MarketScan) -> tuple[tuple[MarketTile, ...], tuple[str, ...]]:
        listings: list[Listing] = []
        missing: list[str] = []
        for quote in scan.quotes.values():
            if quote.change is None or not quote.market_cap:
                missing.append(quote.ticker)
                continue
            sector = TRADINGVIEW_SECTORS.get(quote.sector, quote.sector)
            tile = MarketTile(quote.ticker, quote.company, sector, quote.market_cap, quote.change)
            listings.append((tile, quote.traded))
        # Each class's cap is the whole company priced at that class, so one counts.
        return cls._merge(listings, max), tuple(sorted(missing))

    @staticmethod
    def _merge(
        listings: list[Listing], total: Callable[[Iterable[float]], float]
    ) -> tuple[MarketTile, ...]:
        companies: dict[str, list[Listing]] = defaultdict(list)
        for tile, traded in listings:
            companies[tile.company].append((tile, traded))
        return tuple(
            replace(
                max(classes, key=lambda listing: listing[1])[0],
                weight=total(tile.weight for tile, _ in classes),
            )
            for classes in companies.values()
        )
