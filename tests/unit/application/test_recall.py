import pytest

from bot.application.conversation.recall import recalls
from bot.domain.commands.games.pokemon import PokemonCommand
from bot.domain.shared.command_registry import CommandRegistry
from tests.wiring import wired


class TestRecalls:
    @pytest.fixture
    def registry(self):
        registry = CommandRegistry()
        registry.register(wired(PokemonCommand))
        return registry

    def test_an_unaccented_spelling_is_the_same_command(self, registry):
        assert recalls(registry, [',pokemon booster'], ',pokémon team')

    def test_another_command_is_a_miss(self, registry):
        assert not recalls(registry, [',carro'], ',pokémon')

    def test_an_unknown_command_is_never_recalled(self, registry):
        assert not recalls(registry, [',xyz'], ',xyz')
