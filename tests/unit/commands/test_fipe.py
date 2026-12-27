from typing import ClassVar

import httpx
import pytest

from bot.domain.commands.info.fipe import FipeCommand
from bot.domain.models.contents.message import TextContent
from bot.domain.services.car.fipe_client import FipeClient
from tests.factories.command_data import GroupCommandDataFactory
from tests.wiring import wired


@pytest.fixture
def command():
    return wired(FipeCommand)


class TestExecute:
    MODELS: ClassVar[dict] = {'modelos': [{'codigo': 5940, 'nome': 'A3 1.8'}]}
    YEARS: ClassVar[list] = [
        {'codigo': '2006-1', 'nome': '2006 Gasolina'},
        {'codigo': '2007-1', 'nome': '2007'},
    ]
    DETAILS: ClassVar[dict] = {
        'Marca': 'Audi',
        'Modelo': 'A3 1.8',
        'AnoModelo': 2006,
        'Combustivel': 'Gasolina',
        'Valor': 'R$ 30.000,00',
        'CodigoFipe': '008001-1',
    }

    @pytest.fixture
    def price_route(self, respx_mock):
        price = respx_mock.get(url__regex=r'.*/modelos/5940/anos/[^/]+$')
        respx_mock.get(url__regex=r'.*/modelos/5940/anos$').respond(json=self.YEARS)
        respx_mock.get(url__regex=r'.*/modelos$').respond(json=self.MODELS)
        return price

    @pytest.mark.anyio
    async def test_tries_the_next_year_when_one_has_no_price(self, command, price_route):
        data = GroupCommandDataFactory.build(text=',fipe')
        price_route.mock(
            side_effect=[
                httpx.Response(404, json={'error': 'veículo não encontrado'}),
                httpx.Response(200, json=self.DETAILS),
            ]
        )

        messages = await command.run(data)

        assert '💰 R$ 30.000,00' in messages[0].content.text
        assert '📋 FIPE: 008001-1' in messages[0].content.text

    @pytest.mark.anyio
    async def test_shows_only_the_model_when_no_year_has_a_price(self, command, price_route):
        data = GroupCommandDataFactory.build(text=',fipe')
        price_route.respond(404, json={'error': 'veículo não encontrado'})

        messages = await command.run(data)

        assert 'A3 1.8*' in messages[0].content.text
        assert '💰' not in messages[0].content.text


class TestErrors:
    @pytest.mark.anyio
    async def test_returns_error_text_on_failure(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=',fipe')
        respx_mock.get(url__startswith=FipeClient.BASE_URL).mock(
            side_effect=Exception('Network error')
        )
        messages = await command.run(data)

        assert len(messages) == 1
        assert isinstance(messages[0].content, TextContent)
        assert 'não consegui consultar a FIPE' in messages[0].content.text
