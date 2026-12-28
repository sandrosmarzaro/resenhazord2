from typing import ClassVar

import httpx
import pytest

from bot.domain.commands.games.pokemon import PokemonCommand
from bot.domain.exceptions import ExternalServiceError
from bot.domain.models.contents.message import Buffer, ImageContent
from tests.factories.command_data import GroupCommandDataFactory
from tests.wiring import wired


def _make_pokemon() -> dict:
    return {
        'name': 'pikachu',
        'id': 25,
        'height': 4,
        'weight': 60,
        'types': [{'type': {'name': 'electric'}}],
        'stats': [
            {'stat': {'name': 'hp'}, 'base_stat': 35},
            {'stat': {'name': 'attack'}, 'base_stat': 55},
            {'stat': {'name': 'defense'}, 'base_stat': 40},
            {'stat': {'name': 'speed'}, 'base_stat': 90},
        ],
        'sprites': {
            'front_default': 'https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/25.png',
            'other': {
                'official-artwork': {
                    'front_default': 'https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/other/official-artwork/25.png',
                },
            },
        },
    }


class TestPokemon:
    MOCK_POKEMON: ClassVar[dict] = _make_pokemon()

    MOCK_POKEMON_NO_ARTWORK: ClassVar[dict] = {
        **_make_pokemon(),
        'name': 'missingno',
        'sprites': {
            'front_default': 'https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/0.png',
            'other': {'official-artwork': {'front_default': None}},
        },
    }


@pytest.fixture
def command():
    return wired(PokemonCommand)


class TestMatches:
    @pytest.mark.parametrize(
        ('text', 'expected'),
        [
            (', pokémon', True),
            (',pokémon', True),
            (', pokemon', True),
            (', POKÉMON', True),
            (', pokémon team', True),
            (', pokémon show', True),
            (', pokémon dm', True),
            ('  , pokémon  ', True),
            ('pokémon', False),
            ('hello', False),
            (', pokémon extra', False),
        ],
    )
    def test_matches(self, command, text, expected):
        assert command.parser.matches(text) is expected


class TestSinglePokemon:
    @pytest.mark.anyio
    async def test_returns_image_buffer(self, command, pokemon_route, pokemon_image_route):
        data = GroupCommandDataFactory.build(text=',pokémon')
        pokemon_route.mock(return_value=httpx.Response(200, json=TestPokemon.MOCK_POKEMON))
        messages = await command.run(data)

        assert len(messages) == 1
        assert isinstance(messages[0].content, ImageContent)
        assert isinstance(messages[0].content.source, Buffer)

    @pytest.mark.anyio
    async def test_downloads_official_artwork(self, command, pokemon_route, pokemon_image_route):
        data = GroupCommandDataFactory.build(text=',pokémon')
        pokemon_route.mock(return_value=httpx.Response(200, json=TestPokemon.MOCK_POKEMON))
        await command.run(data)

        request = pokemon_image_route.calls.last.request
        assert 'official-artwork' in str(request.url)

    @pytest.mark.anyio
    async def test_caption_contains_name_type_dex(
        self, command, pokemon_route, pokemon_image_route
    ):
        data = GroupCommandDataFactory.build(text=',pokémon')
        pokemon_route.mock(return_value=httpx.Response(200, json=TestPokemon.MOCK_POKEMON))
        messages = await command.run(data)

        caption = messages[0].content.caption
        assert 'Pikachu' in caption
        assert '⚡' in caption
        assert '#25' in caption

    @pytest.mark.anyio
    async def test_fallback_to_front_default_when_no_artwork(
        self, command, pokemon_route, pokemon_image_route
    ):
        data = GroupCommandDataFactory.build(text=',pokémon')
        pokemon_route.mock(
            return_value=httpx.Response(200, json=TestPokemon.MOCK_POKEMON_NO_ARTWORK)
        )
        await command.run(data)

        request = pokemon_image_route.calls.last.request
        assert str(request.url) == TestPokemon.MOCK_POKEMON_NO_ARTWORK['sprites']['front_default']

    @pytest.mark.anyio
    async def test_view_once_true_by_default(self, command, pokemon_route, pokemon_image_route):
        data = GroupCommandDataFactory.build(text=',pokémon')
        pokemon_route.mock(return_value=httpx.Response(200, json=TestPokemon.MOCK_POKEMON))
        messages = await command.run(data)

        assert messages[0].content.view_once is True

    @pytest.mark.anyio
    async def test_show_flag_disables_view_once(self, command, pokemon_route, pokemon_image_route):
        data = GroupCommandDataFactory.build(text=',pokémon show')
        pokemon_route.mock(return_value=httpx.Response(200, json=TestPokemon.MOCK_POKEMON))
        messages = await command.run(data)

        assert messages[0].content.view_once is False

    @pytest.mark.anyio
    async def test_dm_flag_redirects_jid(self, command, pokemon_route, pokemon_image_route):
        data = GroupCommandDataFactory.build(text=',pokémon dm')
        pokemon_route.mock(return_value=httpx.Response(200, json=TestPokemon.MOCK_POKEMON))
        messages = await command.run(data)

        assert messages[0].jid == data.participant


class TestTeamMode:
    @pytest.mark.anyio
    async def test_returns_grid_image(self, command, pokemon_route, mocker):
        data = GroupCommandDataFactory.build(text=',pokémon team')
        pokemon_route.mock(return_value=httpx.Response(200, json=TestPokemon.MOCK_POKEMON))
        mocker.patch(
            'bot.domain.commands.games.card_booster.build_card_grid',
            return_value=b'grid-image',
        )
        mocker.patch(
            'bot.infrastructure.outside.http_client.HttpClient.get_buffer',
            return_value=b'fake-image',
        )
        messages = await command.run(data)

        assert len(messages) == 1
        assert isinstance(messages[0].content, ImageContent)
        assert isinstance(messages[0].content.source, Buffer)

    @pytest.mark.anyio
    async def test_fetches_6_pokemon(self, command, pokemon_route, mocker):
        data = GroupCommandDataFactory.build(text=',pokémon team')
        pokemon_route.mock(return_value=httpx.Response(200, json=TestPokemon.MOCK_POKEMON))
        mocker.patch(
            'bot.domain.commands.games.card_booster.build_card_grid',
            return_value=b'grid-image',
        )
        mocker.patch(
            'bot.infrastructure.outside.http_client.HttpClient.get_buffer',
            return_value=b'fake-image',
        )
        await command.run(data)

        assert pokemon_route.call_count == 6

    @pytest.mark.anyio
    async def test_caption_has_numbered_labels(self, command, pokemon_route, mocker):
        data = GroupCommandDataFactory.build(text=',pokémon team')
        pokemon_route.mock(return_value=httpx.Response(200, json=TestPokemon.MOCK_POKEMON))
        mocker.patch(
            'bot.domain.commands.games.card_booster.build_card_grid',
            return_value=b'grid-image',
        )
        mocker.patch(
            'bot.infrastructure.outside.http_client.HttpClient.get_buffer',
            return_value=b'fake-image',
        )
        messages = await command.run(data)

        caption = messages[0].content.caption
        assert '*1.*' in caption
        assert 'Pikachu' in caption
        assert '⚡' in caption


class TestUpstreamFailure:
    @pytest.mark.anyio
    async def test_server_error_raises_external_service_error(self, command, pokemon_route):
        data = GroupCommandDataFactory.build(text=',pokémon')
        pokemon_route.mock(return_value=httpx.Response(500))

        with pytest.raises(ExternalServiceError):
            await command.run(data)

    @pytest.mark.anyio
    async def test_team_server_error_raises_external_service_error(self, command, pokemon_route):
        data = GroupCommandDataFactory.build(text=',pokémon team')
        pokemon_route.mock(return_value=httpx.Response(500))

        with pytest.raises(ExternalServiceError):
            await command.run(data)

    @pytest.mark.anyio
    async def test_team_image_server_error_raises_external_service_error(
        self, command, pokemon_route, respx_mock
    ):
        data = GroupCommandDataFactory.build(text=',pokémon team')
        pokemon_route.mock(return_value=httpx.Response(200, json=TestPokemon.MOCK_POKEMON))
        respx_mock.get(url__startswith='https://raw.githubusercontent.com/').mock(
            return_value=httpx.Response(500)
        )

        with pytest.raises(ExternalServiceError):
            await command.run(data)

    @pytest.mark.anyio
    async def test_team_client_error_keeps_the_booster_reply(self, command, pokemon_route):
        data = GroupCommandDataFactory.build(text=',pokémon team')
        pokemon_route.mock(return_value=httpx.Response(404))

        messages = await command.run(data)

        assert messages[0].content.text == 'Ops, não consegui montar o booster agora! 🃏'
