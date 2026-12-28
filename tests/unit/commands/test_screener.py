from dataclasses import replace
from datetime import date

import pytest

from bot.data.info.market_map import DAY, IBOVESPA, MONTH, SP500, WEEK
from bot.domain.commands.media.screener import ScreenerCommand
from bot.domain.models.contents.message import Buffer, ImageContent, TextContent
from bot.domain.models.market_map import MarketSnapshot, MarketTile
from bot.domain.services.market_map.market_heatmap import MarketHeatmap
from tests.factories.command_data import GroupCommandDataFactory
from tests.wiring import wired

IMAGE = b'\x89PNG map'
SNAPSHOT = MarketSnapshot(
    market=IBOVESPA,
    period=DAY,
    index_change=-1.15,
    live=True,
    session=date(2026, 12, 2),
    tiles=(
        MarketTile('EMBJ3', 'EMBRAER', 'Bens Industriais', 3.3, 3.47),
        MarketTile('MGLU3', 'MAGAZ LUIZA', 'Consumo Cíclico', 0.2, -11.13),
    ),
    missing=(),
)


@pytest.fixture
def command():
    return wired(ScreenerCommand)


@pytest.fixture
def heatmap(mocker):
    return mocker.patch.object(MarketHeatmap, 'draw', return_value=(SNAPSHOT, IMAGE))


async def _run(command: ScreenerCommand, text: str):
    messages = await command.run(GroupCommandDataFactory.build(text=text))
    return messages[0].content


async def _caption(command: ScreenerCommand, heatmap, snapshot: MarketSnapshot) -> str:
    heatmap.return_value = (snapshot, IMAGE)
    content = await _run(command, ',screener')
    assert isinstance(content, ImageContent)
    assert isinstance(content.source, Buffer)
    return content.caption or ''


class TestMatches:
    @pytest.mark.parametrize(
        ('text', 'expected'),
        [
            (',screener', True),
            (',heatmap eua', True),
            (',mapa semana', True),
            (', SCREENER eua mês', True),
            ('screener', False),
        ],
    )
    def test_matches(self, command, text, expected):
        assert command.parser.matches(text) is expected


class TestChoice:
    @pytest.mark.anyio
    async def test_defaults_to_the_ibovespa_of_the_day(self, command, heatmap):
        await _run(command, ',screener')

        heatmap.assert_called_once_with(IBOVESPA, DAY)

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('text', 'market', 'period'),
        [
            (',screener eua', SP500, DAY),
            (',screener semana', IBOVESPA, WEEK),
            (',screener eua mês', SP500, MONTH),
            (',mapa MES S&P', SP500, MONTH),
        ],
    )
    async def test_picks_the_market_and_period(self, command, heatmap, text, market, period):
        await _run(command, text)

        heatmap.assert_called_once_with(market, period)

    @pytest.mark.anyio
    async def test_answers_an_unknown_option_with_the_options(self, command, heatmap):
        content = await _run(command, ',screener bancos')

        assert isinstance(content, TextContent)
        assert 'semana' in content.text
        heatmap.assert_not_called()


class TestReply:
    @pytest.mark.anyio
    async def test_sends_the_map(self, command, heatmap):
        content = await _run(command, ',screener')

        assert isinstance(content, ImageContent)
        assert isinstance(content.source, Buffer)
        assert content.source.data == IMAGE

    @pytest.mark.anyio
    async def test_titles_the_market_and_period(self, command, heatmap):
        caption = await _caption(command, heatmap, SNAPSHOT)

        assert caption.startswith('*Ibovespa* — Dia\n')

    @pytest.mark.anyio
    async def test_writes_the_index_and_the_extremes(self, command, heatmap):
        caption = await _caption(command, heatmap, SNAPSHOT)

        assert '-1,15%   🔼 EMBJ3 +3,47%   🔽 MGLU3 -11,13%' in caption

    @pytest.mark.anyio
    async def test_warns_the_quotes_are_late(self, command, heatmap):
        caption = await _caption(command, heatmap, SNAPSHOT)

        assert '15 min de atraso' in caption

    @pytest.mark.anyio
    async def test_dates_the_last_session_when_closed(self, command, heatmap):
        caption = await _caption(command, heatmap, replace(SNAPSHOT, live=False))

        assert 'último pregão (02/12)' in caption

    @pytest.mark.anyio
    async def test_leaves_the_session_out_while_trading(self, command, heatmap):
        caption = await _caption(command, heatmap, SNAPSHOT)

        assert 'último pregão' not in caption

    @pytest.mark.anyio
    async def test_lists_the_papers_left_off_the_map(self, command, heatmap):
        snapshot = replace(SNAPSHOT, missing=('CPLE3', 'SANB11'))

        caption = await _caption(command, heatmap, snapshot)

        assert 'Fora do mapa: CPLE3, SANB11' in caption

    @pytest.mark.anyio
    async def test_says_nothing_of_missing_papers_when_all_fit(self, command, heatmap):
        caption = await _caption(command, heatmap, SNAPSHOT)

        assert 'Fora do mapa' not in caption
