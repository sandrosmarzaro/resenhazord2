from datetime import date, timedelta

import pytest

from bot.data.info.market_map import DAY, IBOVESPA, WEEK
from bot.domain.models.market_map import MarketSnapshot, MarketTile
from bot.domain.services.market_map.heatmap_renderer import HeatmapRenderer
from bot.domain.services.market_map.market_heatmap import MarketHeatmap
from bot.domain.services.market_map.market_snapshots import MarketSnapshots
from bot.domain.shared.work import Work
from tests.wiring import wired

PNG_SIGNATURE = b'\x89PNG'
SNAPSHOT = MarketSnapshot(
    market=IBOVESPA,
    period=DAY,
    index_change=0.4,
    live=True,
    session=date(2026, 12, 2),
    tiles=(MarketTile('VALE3', 'VALE', 'Materiais Básicos', 9.8, 2.5),),
    missing=(),
)


@pytest.fixture
def heatmap():
    return wired(MarketHeatmap)


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def snapshots(mocker):
    return mocker.patch.object(MarketSnapshots, 'take', return_value=SNAPSHOT)


class TestDraw:
    @pytest.mark.anyio
    async def test_draws_the_market_of_the_period(self, heatmap, snapshots):
        snapshot, image = await heatmap.draw(IBOVESPA, DAY)

        assert (snapshot, image[:4]) == (SNAPSHOT, PNG_SIGNATURE)
        snapshots.assert_called_once_with(IBOVESPA, DAY)

    @pytest.mark.anyio
    async def test_renders_on_a_worker_thread(self, heatmap, snapshots, mocker):
        cpu = mocker.spy(Work, 'cpu')

        await heatmap.draw(IBOVESPA, DAY)

        cpu.assert_called_once_with(HeatmapRenderer.render, SNAPSHOT)

    @pytest.mark.anyio
    async def test_reuses_a_recent_map(self, heatmap, snapshots):
        first = await heatmap.draw(IBOVESPA, DAY)

        second = await heatmap.draw(IBOVESPA, DAY)

        assert second == first
        snapshots.assert_called_once_with(IBOVESPA, DAY)

    @pytest.mark.anyio
    async def test_keeps_each_period_apart(self, heatmap, snapshots):
        await heatmap.draw(IBOVESPA, DAY)

        await heatmap.draw(IBOVESPA, WEEK)

        assert [call.args for call in snapshots.call_args_list] == [
            (IBOVESPA, DAY),
            (IBOVESPA, WEEK),
        ]

    @pytest.mark.anyio
    async def test_redraws_an_expired_map(self, heatmap, snapshots, mocker):
        mocker.patch.object(MarketHeatmap, '_TTL', timedelta(0))
        await heatmap.draw(IBOVESPA, DAY)

        await heatmap.draw(IBOVESPA, DAY)

        assert snapshots.call_count == 2
