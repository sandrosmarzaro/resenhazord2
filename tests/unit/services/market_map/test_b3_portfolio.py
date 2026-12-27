import base64
import json

import httpx
import pytest

from bot.domain.exceptions import ExternalServiceError
from bot.domain.models.market_map import B3Paper
from bot.domain.services.market_map.b3_portfolio import B3Portfolio
from tests.wiring import wired

PORTFOLIO_URL = 'https://sistemaswebb3-listados.b3.com.br/indexProxy/indexCall/GetPortfolioDay/'


def _paper(cod: str, asset: str, segment: str, part: str) -> dict:
    return {'segment': segment, 'cod': cod, 'asset': asset, 'type': 'PN      N2', 'part': part}


def _portfolio(*papers: dict) -> httpx.Response:
    return httpx.Response(
        200, json={'page': {'totalRecords': len(papers)}, 'results': list(papers)}
    )


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def portfolio(respx_mock):
    return respx_mock.get(url__startswith=PORTFOLIO_URL)


class TestPapers:
    @pytest.mark.anyio
    async def test_reads_each_paper(self, portfolio):
        portfolio.mock(
            return_value=_portfolio(
                _paper('PETR4', 'PETROBRAS', 'Petróleo, Gás e Biocombustíveis', '7,651')
            )
        )

        papers = await wired(B3Portfolio).papers('IBOV')

        assert papers == (B3Paper('PETR4', 'PETROBRAS', 'Petróleo e Gás', 7.651),)

    @pytest.mark.anyio
    async def test_folds_a_segment_into_its_sector(self, portfolio):
        portfolio.mock(
            return_value=_portfolio(
                _paper('JBSS32', 'JBS', 'Cons N  Básico / Alimentos Processados', '1,2')
            )
        )

        papers = await wired(B3Portfolio).papers('IBOV')

        assert papers[0].sector == 'Consumo Não Cíclico'

    @pytest.mark.anyio
    async def test_keeps_an_unknown_segment_by_its_name(self, portfolio):
        portfolio.mock(
            return_value=_portfolio(_paper('NEW3', 'NOVA', 'Espacial  / Foguetes', '0,1'))
        )

        papers = await wired(B3Portfolio).papers('IBOV')

        assert papers[0].sector == 'Espacial'

    @pytest.mark.anyio
    async def test_asks_for_the_index_by_sector(self, portfolio):
        portfolio.mock(return_value=_portfolio())

        await wired(B3Portfolio).papers('IBOV')

        encoded = portfolio.calls.last.request.url.path.rsplit('/', 1)[1]
        query = json.loads(base64.b64decode(encoded))
        assert (query['index'], query['segment']) == ('IBOV', '2')


class TestErrors:
    @pytest.mark.anyio
    async def test_a_refused_portfolio_is_an_upstream_failure(self, portfolio):
        portfolio.mock(return_value=httpx.Response(403))
        b3 = wired(B3Portfolio)

        with pytest.raises(ExternalServiceError):
            await b3.papers('IBOV')
