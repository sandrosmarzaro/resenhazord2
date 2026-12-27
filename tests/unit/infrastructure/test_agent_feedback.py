import pytest

from bot.domain.commands.games.pokemon import PokemonCommand
from bot.domain.shared.command_registry import CommandRegistry
from bot.infrastructure.llm.agent_feedback import AgentFeedback
from tests.wiring import wired


class TestRecalls:
    @pytest.fixture
    def feedback(self):
        registry = CommandRegistry()
        registry.register(wired(PokemonCommand))
        return AgentFeedback(registry)

    def test_an_unaccented_spelling_is_the_same_command(self, feedback):
        assert feedback.recalls([',pokemon booster'], ',pokémon team')

    def test_another_command_is_a_miss(self, feedback):
        assert not feedback.recalls([',carro'], ',pokémon')

    def test_an_unknown_command_is_never_recalled(self, feedback):
        assert not feedback.recalls([',xyz'], ',xyz')
