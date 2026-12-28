import pytest

from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import CommandConfig, ParsedCommand
from bot.domain.models.contents.message import BotMessage
from bot.domain.shared.command_registry import CommandRegistry, DuplicateNameError


class FakeCommand(Command):
    @property
    def config(self) -> CommandConfig:
        return CommandConfig(name='fake')

    @property
    def menu_description(self) -> str:
        return 'A fake command'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        return []


class AnotherCommand(Command):
    @property
    def config(self) -> CommandConfig:
        return CommandConfig(name='another')

    @property
    def menu_description(self) -> str:
        return 'Another command'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        return []


def _named(name: str, *aliases: str) -> Command:
    class Named(FakeCommand):
        @property
        def config(self) -> CommandConfig:
            return CommandConfig(name=name, aliases=list(aliases))

    return Named()


class TestCommandRegistry:
    def test_register_and_get_strategy(self):
        registry = CommandRegistry()
        registry.register(FakeCommand())

        assert registry.get_strategy(',fake') is not None
        assert registry.get_strategy(',unknown') is None

    def test_get_strategy_returns_first_match(self):
        registry = CommandRegistry()
        cmd1 = FakeCommand()
        cmd2 = AnotherCommand()
        registry.register(cmd1)
        registry.register(cmd2)

        assert registry.get_strategy(',fake') is cmd1
        assert registry.get_strategy(',another') is cmd2

    @pytest.mark.parametrize(
        ('text', 'name'),
        [
            (',ban @1', 'ban'),
            (',bandeira brasil', 'bandeira'),
            (',audio oi', 'áudio'),
            (' , ÁUDIO oi', 'áudio'),
            (',rule34', 'rule 34'),
            (',rule 34', 'rule 34'),
            (',bandeiras', 'bandeira'),
            ('menu', None),
            ('banana é bom', None),
            ('bom dia', None),
            (',', None),
        ],
    )
    def test_the_longest_name_that_starts_the_text_wins(self, text, name):
        registry = CommandRegistry()
        for known in ('ban', 'bandeira', 'áudio', 'rule 34', 'menu'):
            registry.register(_named(known))

        found = registry.get_strategy(text)

        assert (found and found.config.name) == name

    def test_an_empty_registry_finds_nothing(self):
        assert CommandRegistry().get_strategy(',ban') is None

    def test_a_command_registered_after_a_lookup_is_found(self):
        registry = CommandRegistry()
        registry.register(_named('ban'))
        registry.get_strategy(',bandeira')
        registry.register(_named('bandeira'))

        assert registry.get_strategy(',bandeira').config.name == 'bandeira'

    def test_two_commands_cannot_share_a_name(self):
        registry = CommandRegistry()
        registry.register(_named('ban', 'fora'))
        repeated = _named('Fora')

        with pytest.raises(DuplicateNameError, match='fora'):
            registry.register(repeated)

    def test_a_refused_command_leaves_nothing_behind(self):
        registry = CommandRegistry()
        ban = _named('ban')
        registry.register(ban)
        repeated = _named('expulsar', 'ban')

        with pytest.raises(DuplicateNameError):
            registry.register(repeated)

        assert (registry.commands, registry.get_by_name('expulsar')) == ([ban], None)

    def test_commands(self):
        registry = CommandRegistry()
        cmd1 = FakeCommand()
        cmd2 = AnotherCommand()
        registry.register(cmd1)
        registry.register(cmd2)

        all_cmds = registry.commands
        assert len(all_cmds) == 2
        assert cmd1 in all_cmds
        assert cmd2 in all_cmds


class TestGetByName:
    def test_returns_command_for_canonical_name(self):
        registry = CommandRegistry()
        cmd = FakeCommand()
        registry.register(cmd)

        assert registry.get_by_name('fake') is cmd

    def test_lookup_is_case_insensitive(self):
        registry = CommandRegistry()
        cmd = FakeCommand()
        registry.register(cmd)

        assert registry.get_by_name('FAKE') is cmd

    def test_returns_none_for_unknown_name(self):
        registry = CommandRegistry()
        registry.register(FakeCommand())

        assert registry.get_by_name('missing') is None


class TestStrategyFastPath:
    def test_leading_token_lookup_returns_match_via_index(self, mocker):
        registry = CommandRegistry()
        fake = FakeCommand()
        another = AnotherCommand()
        registry.register(fake)
        registry.register(another)
        spy = mocker.spy(another.parser, 'matches')

        assert registry.get_strategy(',fake') is fake
        spy.assert_not_called()


class TestMultiWordAliasMatching:
    def test_rule_34_aliases_match_with_and_without_space(self):
        from bot.composition.commands import register_all_commands
        from bot.settings import Settings

        registry = register_all_commands(Settings()).registry

        cmd = registry.get_by_name('rule 34')
        assert cmd is not None
        assert cmd.parser.matches(',rule34') is True
        assert cmd.parser.matches(',rule 34') is True


class TestSpelling:
    @pytest.mark.parametrize('text', [',áudio', ',audio', ',ÁUDIO oi'])
    def test_a_name_answers_without_its_accent(self, text):
        registry = CommandRegistry()
        audio = _named('áudio')
        registry.register(audio)

        assert registry.get_strategy(text) is audio

    def test_another_letter_in_place_of_the_accented_one_is_no_command(self):
        registry = CommandRegistry()
        registry.register(_named('áudio'))

        assert registry.get_strategy(',xudio') is None
