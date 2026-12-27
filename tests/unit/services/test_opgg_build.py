import pytest

from bot.domain.services.game.opgg_build import OpggBuild
from bot.domain.services.game.opgg_client import OpggClient, OpggMcpError

EVERYTHING = {
    'core_items': {'ids_names': ['Item A', 'Item B', 'Item C', 'Item D', 'Item E'], 'win': 321},
    'boots': {'ids_names': ['Bota A', 'Bota B']},
    'runes': {
        'primary_page_name': 'Precision',
        'primary_rune_names': ['Conqueror', 'Triumph', 'Alacrity'],
        'secondary_page_name': 'Resolve',
        'secondary_rune_names': ['Second Wind', 'Unflinching', 'Revitalize'],
    },
    'summoner_spells': {'ids': [4, 12]},
}


@pytest.fixture
def opgg(mocker):
    return mocker.AsyncMock(spec=OpggClient)


def _answers(opgg, data: dict) -> OpggBuild:
    opgg.get_champion_analysis.return_value = {'lolgetchampionanalysis': {'data': data}}
    return OpggBuild(opgg)


class TestLines:
    @pytest.mark.anyio
    async def test_shows_what_works_on_the_champion(self, opgg):
        lines = await _answers(opgg, EVERYTHING).lines('Garen')

        assert lines == [
            '🛡️ Build (321 jogos):',
            '📦 Item A  📦 Item B  📦 Item C  📦 Item D',
            '👟 Bota A',
            '🏆 Runes: Precision: Conqueror, Triumph  •  Resolve: Second Wind, Unflinching',
            '🧙‍♂️ ✨ Flash  🌀 Teleport',
        ]
        opgg.get_champion_analysis.assert_awaited_once_with(champion_name='Garen')

    @pytest.mark.anyio
    async def test_the_second_page_of_runes_is_optional(self, opgg):
        runes = {'primary_page_name': 'Precision', 'primary_rune_names': ['Conqueror']}

        lines = await _answers(opgg, {'runes': runes}).lines('Garen')

        assert lines == ['🏆 Runes: Precision: Conqueror']

    @pytest.mark.anyio
    @pytest.mark.parametrize('data', [{}, {'summoner_spells': {'ids': [9999]}}])
    async def test_nothing_to_show_is_none(self, opgg, data):
        assert await _answers(opgg, data).lines('Garen') is None

    @pytest.mark.anyio
    @pytest.mark.parametrize('error', [OpggMcpError('down'), RuntimeError('boom')])
    async def test_a_failure_is_none(self, opgg, error):
        opgg.get_champion_analysis.side_effect = error

        assert await OpggBuild(opgg).lines('Garen') is None
