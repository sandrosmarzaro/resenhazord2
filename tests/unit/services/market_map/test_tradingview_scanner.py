import json
from datetime import date

import httpx
import pytest

from bot.data.info.market_map import IBOVESPA, SP500, WEEK
from bot.domain.exceptions import ExternalServiceError
from bot.domain.models.market_map import Quote
from bot.domain.services.market_map.tradingview_scanner import TradingViewScanner
from tests.wiring import wired

BRAZIL_URL = 'https://scanner.tradingview.com/brazil/scan'
# 2026-12-02 10:00 in São Paulo, the open of the daily bar.
SESSION_OPEN = 1796216400


def _row(symbol: str, *values: object) -> dict:
    return {'s': symbol, 'd': [symbol.split(':')[1], *values]}


def _scan(*rows: dict) -> httpx.Response:
    return httpx.Response(200, json={'totalCount': len(rows), 'data': list(rows)})


INDEX_ROW = _row('BMFBOVESPA:IBOV', None, None, None, 'market', SESSION_OPEN, 'Ibovespa', -1.15)
PETR4_ROW = _row(
    'BMFBOVESPA:PETR4', 'Energy Minerals', 5.7e11, 2.0e9, 'market', SESSION_OPEN, 'Petrobras', 3.2
)
SANB11_ROW = _row(
    'BMFBOVESPA:SANB11', 'Finance', None, None, 'market', SESSION_OPEN, 'Santander', -0.5
)


@pytest.fixture
def anyio_backend():
    return 'asyncio'


class TestScan:
    @pytest.mark.anyio
    async def test_reads_the_index_change(self, respx_mock):
        respx_mock.post(BRAZIL_URL).mock(return_value=_scan(INDEX_ROW, PETR4_ROW))

        scan = await wired(TradingViewScanner).scan(IBOVESPA, WEEK)

        assert (scan.index_change, scan.live, scan.session) == (-1.15, True, date(2026, 12, 2))

    @pytest.mark.anyio
    async def test_reads_each_paper(self, respx_mock):
        respx_mock.post(BRAZIL_URL).mock(return_value=_scan(INDEX_ROW, PETR4_ROW))

        scan = await wired(TradingViewScanner).scan(IBOVESPA, WEEK)

        assert scan.quotes == {
            'PETR4': Quote(
                'PETR4', 'Petrobras', 'Energy Minerals', change=3.2, market_cap=5.7e11, traded=2.0e9
            )
        }

    @pytest.mark.anyio
    async def test_counts_a_paper_without_trades_as_untraded(self, respx_mock):
        respx_mock.post(BRAZIL_URL).mock(return_value=_scan(INDEX_ROW, SANB11_ROW))

        scan = await wired(TradingViewScanner).scan(IBOVESPA, WEEK)

        assert scan.quotes['SANB11'].traded == 0

    @pytest.mark.anyio
    async def test_asks_for_the_index_its_papers_and_the_period(self, respx_mock):
        route = respx_mock.post('https://scanner.tradingview.com/america/scan').mock(
            return_value=_scan(
                _row('SP:SPX', None, None, None, 'market', SESSION_OPEN, 'S&P 500', 0.4)
            )
        )

        await wired(TradingViewScanner).scan(SP500, WEEK)

        body = json.loads(route.calls.last.request.content)
        assert body['symbols'] == {'tickers': ['SP:SPX'], 'symbolset': ['SYML:SP;SPX']}
        assert body['columns'][-1] == 'Perf.W'

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('description', 'company'),
        [
            ('Alphabet Inc. Class A', 'Alphabet Inc.'),
            ('Fox Corporation Class B', 'Fox Corporation'),
            ('FedEx Corporation', 'FedEx Corporation'),
        ],
    )
    async def test_names_the_company_without_its_share_class(
        self, respx_mock, description, company
    ):
        paper = _row(
            'NASDAQ:GOOGL', 'Technology Services', 3.5e12, 9e9, 'market', 0, description, 1.0
        )
        respx_mock.post('https://scanner.tradingview.com/america/scan').mock(
            return_value=_scan(_row('SP:SPX', None, None, None, 'market', 0, 'S&P 500', 0.4), paper)
        )

        scan = await wired(TradingViewScanner).scan(SP500, WEEK)

        assert scan.quotes['GOOGL'].company == company

    @pytest.mark.anyio
    async def test_marks_a_closed_exchange(self, respx_mock):
        closed = _row(
            'BMFBOVESPA:IBOV', None, None, None, 'out_of_session', SESSION_OPEN, 'Ibovespa', -1.15
        )
        respx_mock.post(BRAZIL_URL).mock(return_value=_scan(closed))

        scan = await wired(TradingViewScanner).scan(IBOVESPA, WEEK)

        assert scan.live is False


class TestErrors:
    @pytest.mark.anyio
    async def test_a_refused_scan_is_an_upstream_failure(self, respx_mock):
        respx_mock.post(BRAZIL_URL).mock(return_value=httpx.Response(403))
        scanner = wired(TradingViewScanner)

        with pytest.raises(ExternalServiceError):
            await scanner.scan(IBOVESPA, WEEK)

    @pytest.mark.anyio
    async def test_a_scan_without_the_index_is_an_upstream_failure(self, respx_mock):
        respx_mock.post(BRAZIL_URL).mock(return_value=_scan(PETR4_ROW))
        scanner = wired(TradingViewScanner)

        with pytest.raises(ExternalServiceError):
            await scanner.scan(IBOVESPA, WEEK)
