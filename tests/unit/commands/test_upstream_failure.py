import httpx
import pytest

from bot.domain.commands.faith.bible import BibleCommand
from bot.domain.commands.fun.animal import AnimalCommand
from bot.domain.commands.fun.lottery import LotteryCommand
from bot.domain.commands.fun.puppy import PuppyCommand
from bot.domain.commands.games.clash_royale import ClashRoyaleCommand
from bot.domain.commands.games.league_of_legends import LeagueOfLegendsCommand
from bot.domain.commands.info.car import CarCommand
from bot.domain.commands.info.fipe import FipeCommand
from bot.domain.commands.info.meal_recipes import MealRecipesCommand
from bot.domain.commands.media.music import MusicCommand
from bot.domain.exceptions import ExternalServiceError
from tests.factories.command_data import GroupCommandDataFactory
from tests.wiring import wired

COMMANDS = [
    pytest.param(wired(AnimalCommand), ',animal', 'não achei nenhum bichinho', id='animal'),
    pytest.param(wired(BibleCommand), ',bíblia', 'fora do ar', id='bíblia'),
    pytest.param(wired(CarCommand), ',carro', 'não achei esse carro', id='carro'),
    pytest.param(wired(ClashRoyaleCommand), ',cr', 'Erro ao buscar carta', id='cr'),
    pytest.param(wired(FipeCommand), ',fipe', 'não consegui consultar a FIPE', id='fipe'),
    pytest.param(wired(LotteryCommand), ',bicho', 'Erro ao buscar resultados', id='bicho'),
    pytest.param(wired(MealRecipesCommand), ',comida', 'não achei essa receita', id='comida'),
    pytest.param(wired(MusicCommand), ',música', 'não consegui buscar música', id='deezer'),
    pytest.param(wired(MusicCommand), ',música free', 'não consegui buscar música', id='jamendo'),
    pytest.param(wired(PuppyCommand), ',puppy', 'não consegui pegar a imagem', id='puppy'),
    pytest.param(
        wired(LeagueOfLegendsCommand, opgg_mcp_url='https://mcp-api.op.gg/mcp'),
        ',lol',
        'não achei esse campeão',
        id='lol',
    ),
]


@pytest.mark.anyio
@pytest.mark.parametrize(('command', 'text', '_reply'), COMMANDS)
async def test_a_server_error_is_retried(command, text, _reply, respx_mock):
    respx_mock.route().mock(return_value=httpx.Response(500))
    data = GroupCommandDataFactory.build(text=text)

    with pytest.raises(ExternalServiceError):
        await command.run(data)


@pytest.mark.anyio
@pytest.mark.parametrize(('command', 'text', '_reply'), COMMANDS)
async def test_a_timeout_is_retried(command, text, _reply, respx_mock):
    respx_mock.route().mock(side_effect=httpx.ReadTimeout('slow'))
    data = GroupCommandDataFactory.build(text=text)

    with pytest.raises(ExternalServiceError):
        await command.run(data)


@pytest.mark.anyio
@pytest.mark.parametrize(('command', 'text', 'reply'), COMMANDS)
async def test_a_client_error_keeps_the_command_reply(command, text, reply, respx_mock):
    respx_mock.route().mock(return_value=httpx.Response(404, json={'error': 'gone'}))
    data = GroupCommandDataFactory.build(text=text)

    messages = await command.run(data)

    assert reply in messages[0].content.text
