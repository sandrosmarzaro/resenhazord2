from datetime import date

import pytest
from structlog.testing import capture_logs

from bot.data.info.market_map import DAY, IBOVESPA, MARKET_MAP_UNAVAILABLE, SP500
from bot.domain.exceptions import ExternalServiceError
from bot.domain.models.market_map import B3Paper, MarketScan, MarketTile, Quote
from bot.domain.services.market_map.b3_portfolio import B3Portfolio
from bot.domain.services.market_map.market_snapshots import MarketSnapshots
from bot.domain.services.market_map.tradingview_scanner import TradingViewScanner
from tests.wiring import wired

SESSION = date(2026, 12, 2)


def _scan(*quotes: Quote) -> MarketScan:
    return MarketScan(
        index_change=-1.15,
        live=True,
        session=SESSION,
        quotes=frozendict({quote.ticker: quote for quote in quotes}),
    )


def _quote(ticker: str, change: float | None, traded: float = 1.0, **fields) -> Quote:
    defaults = {'company': ticker, 'sector': 'Finance', 'market_cap': 1e9}
    return Quote(ticker, change=change, traded=traded, **(defaults | fields))


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def scanner(mocker):
    return mocker.patch.object(TradingViewScanner, 'scan')


@pytest.fixture
def portfolio(mocker):
    return mocker.patch.object(B3Portfolio, 'papers')


class TestIbovespa:
    @pytest.mark.anyio
    async def test_sizes_and_groups_by_the_b3_portfolio(self, scanner, portfolio):
        scanner.return_value = _scan(_quote('VALE3', 2.5))
        portfolio.return_value = (B3Paper('VALE3', 'VALE', 'Materiais Básicos', 9.8),)

        snapshot = await wired(MarketSnapshots).take(IBOVESPA, DAY)

        assert snapshot.tiles == (MarketTile('VALE3', 'VALE', 'Materiais Básicos', 9.8, 2.5),)
        portfolio.assert_called_once_with('IBOV')

    @pytest.mark.anyio
    async def test_merges_share_classes_into_the_most_traded(self, scanner, portfolio):
        scanner.return_value = _scan(
            _quote('PETR3', 1.0, traded=3e8), _quote('PETR4', 2.0, traded=2e9)
        )
        portfolio.return_value = (
            B3Paper('PETR3', 'PETROBRAS', 'Petróleo e Gás', 4.75),
            B3Paper('PETR4', 'PETROBRAS', 'Petróleo e Gás', 7.5),
        )

        snapshot = await wired(MarketSnapshots).take(IBOVESPA, DAY)

        assert snapshot.tiles == (MarketTile('PETR4', 'PETROBRAS', 'Petróleo e Gás', 12.25, 2.0),)

    @pytest.mark.anyio
    async def test_lists_the_papers_it_cannot_draw(self, scanner, portfolio):
        scanner.return_value = _scan(_quote('VALE3', 2.5), _quote('SANB11', None))
        portfolio.return_value = (
            B3Paper('VALE3', 'VALE', 'Materiais Básicos', 9.8),
            B3Paper('SANB11', 'SANTANDER BR', 'Financeiro', 0.5),
            B3Paper('CPLE3', 'COPEL', 'Utilidade Pública', 1.1),
        )

        snapshot = await wired(MarketSnapshots).take(IBOVESPA, DAY)

        assert snapshot.missing == ('CPLE3', 'SANB11')

    @pytest.mark.anyio
    async def test_reports_a_paper_left_off_the_map(self, scanner, portfolio):
        scanner.return_value = _scan(_quote('VALE3', 2.5))
        portfolio.return_value = (
            B3Paper('VALE3', 'VALE', 'Materiais Básicos', 9.8),
            B3Paper('CPLE3', 'COPEL', 'Utilidade Pública', 1.1),
        )

        with capture_logs() as logs:
            await wired(MarketSnapshots).take(IBOVESPA, DAY)

        assert logs == [
            {
                'event': 'upstream_failed',
                'log_level': 'warning',
                'upstream': 'tradingview',
                'market': 'Ibovespa',
                'missing': ['CPLE3'],
            }
        ]

    @pytest.mark.anyio
    async def test_reports_nothing_when_every_paper_fits(self, scanner, portfolio):
        scanner.return_value = _scan(_quote('VALE3', 2.5))
        portfolio.return_value = (B3Paper('VALE3', 'VALE', 'Materiais Básicos', 9.8),)

        with capture_logs() as logs:
            await wired(MarketSnapshots).take(IBOVESPA, DAY)

        assert logs == []


class TestSp500:
    @pytest.mark.anyio
    async def test_sizes_by_market_cap_in_a_portuguese_sector(self, scanner):
        scanner.return_value = _scan(_quote('JPM', 0.7, market_cap=8e11))

        snapshot = await wired(MarketSnapshots).take(SP500, DAY)

        assert snapshot.tiles == (MarketTile('JPM', 'JPM', 'Finanças', 8e11, 0.7),)

    @pytest.mark.anyio
    async def test_keeps_an_unknown_sector_in_english(self, scanner):
        scanner.return_value = _scan(_quote('XYZ', 0.7, sector='Space'))

        snapshot = await wired(MarketSnapshots).take(SP500, DAY)

        assert snapshot.tiles[0].sector == 'Space'

    @pytest.mark.anyio
    async def test_counts_a_company_once_across_its_share_classes(self, scanner):
        # Live caps on 2026-12-03: each class's cap follows its own price.
        scanner.return_value = _scan(
            _quote(
                'GOOGL',
                company='Alphabet Inc.',
                change=-0.22,
                traded=9e9,
                market_cap=3539332419998.07,
            ),
            _quote(
                'GOOG',
                company='Alphabet Inc.',
                change=-0.33,
                traded=5e9,
                market_cap=3536664231123.51,
            ),
            _quote(
                'FOXA', company='Fox Corporation', change=0.4, traded=3e8, market_cap=36573981587.08
            ),
            _quote(
                'FOX', company='Fox Corporation', change=0.5, traded=1e8, market_cap=36476445964.34
            ),
            _quote(
                'NWSA',
                company='News Corporation',
                change=0.1,
                traded=2e8,
                market_cap=14331724967.63,
            ),
            _quote(
                'NWS', company='News Corporation', change=0.2, traded=1e8, market_cap=14406234807.91
            ),
        )

        snapshot = await wired(MarketSnapshots).take(SP500, DAY)

        assert sorted((tile.ticker, tile.weight, tile.change) for tile in snapshot.tiles) == [
            ('FOXA', 36573981587.08, 0.4),
            ('GOOGL', 3539332419998.07, -0.22),
            ('NWSA', 14406234807.91, 0.1),
        ]

    @pytest.mark.anyio
    async def test_lists_the_papers_without_a_change_or_a_cap(self, scanner):
        scanner.return_value = _scan(
            _quote('AAPL', 0.3),
            _quote('NEWCO', None),
            _quote('HONA', 0.1, market_cap=None),
        )

        snapshot = await wired(MarketSnapshots).take(SP500, DAY)

        assert snapshot.missing == ('HONA', 'NEWCO')


class TestSnapshot:
    @pytest.mark.anyio
    async def test_carries_the_index_and_its_session(self, scanner):
        scanner.return_value = _scan(_quote('AAPL', 0.3))

        snapshot = await wired(MarketSnapshots).take(SP500, DAY)

        assert (snapshot.index_change, snapshot.live, snapshot.session) == (-1.15, True, SESSION)

    @pytest.mark.anyio
    async def test_finds_the_biggest_rise_and_fall(self, scanner):
        scanner.return_value = _scan(
            _quote('AAPL', 0.3, market_cap=1.0),
            _quote('NVDA', 4.2, market_cap=2.0),
            _quote('TSLA', -3.1, market_cap=3.0),
        )
        snapshot = await wired(MarketSnapshots).take(SP500, DAY)

        rise, fall = snapshot.extremes()

        assert (rise.ticker, fall.ticker) == ('NVDA', 'TSLA')

    @pytest.mark.anyio
    async def test_refuses_a_scan_with_nothing_to_draw(self, scanner):
        scanner.return_value = _scan(_quote('AAPL', None))
        snapshots = wired(MarketSnapshots)

        with pytest.raises(ExternalServiceError) as raised:
            await snapshots.take(SP500, DAY)

        assert raised.value.user_message == MARKET_MAP_UNAVAILABLE
