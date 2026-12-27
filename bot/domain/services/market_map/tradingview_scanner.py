import re
from datetime import UTC, datetime
from typing import Any, ClassVar

import httpx

from bot.data.info.market_map import (
    MARKET_MAP_UNAVAILABLE,
    TRADINGVIEW_COLUMNS,
    TRADINGVIEW_LIVE_SESSION,
    TRADINGVIEW_SCAN_LIMIT,
    TRADINGVIEW_SCAN_URL,
    Market,
    Period,
)
from bot.domain.exceptions import ExternalServiceError
from bot.domain.models.market_map import MarketScan, Quote
from bot.ports.outside.http_port import HttpPort


class TradingViewScanner:
    # "Alphabet Inc. Class A" and "Alphabet Inc. Class C" are one company.
    _SHARE_CLASS: ClassVar[re.Pattern[str]] = re.compile(r'\s+Class\s+\w+$')

    def __init__(self, http: HttpPort) -> None:
        self._http = http

    async def scan(self, market: Market, period: Period) -> MarketScan:
        columns = [*TRADINGVIEW_COLUMNS, period.column]
        body = {
            'columns': columns,
            'symbols': {'tickers': [market.index_ticker], 'symbolset': [market.constituents]},
            'range': [0, TRADINGVIEW_SCAN_LIMIT],
        }
        try:
            response = await self._http.post(
                TRADINGVIEW_SCAN_URL.format(screener=market.screener), json=body
            )
            response.raise_for_status()
            rows = {
                row['s']: dict(zip(columns, row['d'], strict=True))
                for row in response.json()['data']
            }
            return self._market_scan(rows, market.index_ticker, period)
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
            raise ExternalServiceError(MARKET_MAP_UNAVAILABLE, detail=repr(error)) from error

    @classmethod
    def _market_scan(
        cls, rows: dict[str, dict[str, Any]], index_ticker: str, period: Period
    ) -> MarketScan:
        index = rows.pop(index_ticker)
        return MarketScan(
            index_change=float(index[period.column]),
            live=index['current_session'] == TRADINGVIEW_LIVE_SESSION,
            session=datetime.fromtimestamp(index['time'], UTC).date(),
            quotes=frozendict({row['name']: cls._quote(row, period) for row in rows.values()}),
        )

    @classmethod
    def _quote(cls, row: dict[str, Any], period: Period) -> Quote:
        return Quote(
            ticker=row['name'],
            company=cls._SHARE_CLASS.sub('', row['description']),
            sector=row['sector'],
            change=row[period.column],
            market_cap=row['market_cap_basic'],
            traded=row['Value.Traded'] or 0,
        )
