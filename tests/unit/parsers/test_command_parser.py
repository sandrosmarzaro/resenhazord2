import pytest

from bot.domain.commands.bot.menu import MenuCommand
from bot.domain.commands.faith.quran import QuranCommand
from bot.domain.commands.faith.torah import TorahCommand
from bot.domain.commands.football.football_player import FootballPlayerCommand
from bot.domain.commands.football.football_standings import FootballStandingsCommand
from bot.domain.commands.football.football_team import FootballTeamCommand
from bot.domain.commands.fun.lottery import LotteryCommand
from bot.domain.commands.fun.puppy import PuppyCommand
from bot.domain.commands.games.game import GameCommand
from bot.domain.commands.info.currency import CurrencyCommand
from bot.domain.commands.info.movie_series import MovieSeriesCommand
from bot.domain.commands.info.my_anime_list import MyAnimeListCommand
from bot.domain.commands.media.audio import AudioCommand
from bot.domain.commands.media.sticker import StickerCommand
from bot.domain.models.command.config import ArgType, CommandConfig, OptionDef
from bot.domain.parsers.command_parser import CommandParser
from bot.domain.shared.command_registry import CommandRegistry
from tests.wiring import wired


class TestSimpleCommand:
    def setup_method(self):
        self.parser = CommandParser(CommandConfig(name='oi'))

    @pytest.mark.parametrize(
        ('text', 'expected'),
        [
            (', oi', True),
            (',oi', True),
            (', OI', True),
            ('  , oi  ', True),
            ('\t,\toi\t', True),
            ('oi', False),
            (', oi test', False),
            (', oie', False),
        ],
    )
    def test_matches(self, text, expected):
        assert self.parser.matches(text) == expected

    def test_parse_simple(self):
        result = self.parser.parse(', oi')
        assert result.command_name == 'oi'
        assert len(result.flags) == 0
        assert len(result.options) == 0
        assert result.rest == ''


class TestCommandWithDiacritics:
    def setup_method(self):
        self.parser = CommandParser(CommandConfig(name='pokémon', flags=['team', 'show', 'dm']))

    @pytest.mark.parametrize(
        ('text', 'expected'),
        [
            (',pokémon', True),
            (',pokemon', True),
            (',pokémon team', True),
            (',pokémon show dm', True),
            (',pokémon dm show', True),
            (',pokémon team show dm', True),
            (',pokémon dm team show', True),
            (',pokemon team show dm', True),
            (',pokémon hello', False),
        ],
    )
    def test_matches(self, text, expected):
        assert self.parser.matches(text) == expected

    def test_parse_flags(self):
        result = self.parser.parse(',pokémon team show dm')
        assert result.command_name == 'pokémon'
        assert result.flags == {'team', 'show', 'dm'}
        assert result.rest == ''

    def test_parse_partial_flags(self):
        result = self.parser.parse(',pokémon show')
        assert result.flags == {'show'}

    def test_parse_no_flags(self):
        result = self.parser.parse(',pokémon')
        assert len(result.flags) == 0


class TestCommandWithAliases:
    def setup_method(self):
        self.parser = CommandParser(
            CommandConfig(name='anime', aliases=['manga'], flags=['show', 'dm'])
        )

    @pytest.mark.parametrize(
        ('text', 'expected'),
        [
            (',anime', True),
            (',manga', True),
            (',anime show', True),
            (',manga dm', True),
            (',anime show dm', True),
            (',animee', False),
        ],
    )
    def test_matches(self, text, expected):
        assert self.parser.matches(text) == expected

    def test_parse_anime(self):
        result = self.parser.parse(',anime show')
        assert result.command_name == 'anime'
        assert result.flags == {'show'}

    def test_parse_manga(self):
        result = self.parser.parse(',manga dm')
        assert result.command_name == 'manga'
        assert result.flags == {'dm'}


class TestCommandWithOptions:
    def setup_method(self):
        self.parser = CommandParser(
            CommandConfig(
                name='stic',
                options=[OptionDef(name='type', values=['crop', 'full', 'circle', 'rounded'])],
            )
        )

    @pytest.mark.parametrize(
        ('text', 'expected'),
        [
            (',stic', True),
            (',stic crop', True),
            (',stic full', True),
            (',stic circle', True),
            (',stic rounded', True),
            (',stic hello', False),
        ],
    )
    def test_matches(self, text, expected):
        assert self.parser.matches(text) == expected

    def test_parse_option_value(self):
        result = self.parser.parse(',stic crop')
        assert result.options.get('type') == 'crop'

    def test_parse_option_named_before_its_value(self):
        result = self.parser.parse(',stic type crop')

        assert result.options == {'type': 'crop'}
        assert result.rest == ''

    def test_option_name_with_an_undeclared_value_stays_in_the_rest(self):
        result = self.parser.parse(',stic type hello')

        assert result.options == {}
        assert result.rest == 'type hello'

    def test_option_named_twice_keeps_the_first_value(self):
        result = self.parser.parse(',stic type crop type full')

        assert result.options == {'type': 'crop'}
        assert result.rest == 'type full'

    def test_parse_no_option(self):
        result = self.parser.parse(',stic')
        assert len(result.options) == 0


class TestCommandWithOptionsAndFlagsAndArgs:
    def setup_method(self):
        self.parser = CommandParser(
            CommandConfig(
                name='img',
                options=[
                    OptionDef(name='resolution', values=['sd', 'hd', 'fhd', 'qhd', '4k']),
                    OptionDef(
                        name='model',
                        values=[
                            'flux-pro',
                            'flux-realism',
                            'flux-anime',
                            'flux-3d',
                            'flux',
                            'cablyai',
                            'turbo',
                        ],
                    ),
                ],
                flags=['show', 'dm'],
                args=ArgType.OPTIONAL,
            )
        )

    @pytest.mark.parametrize(
        ('text', 'expected'),
        [
            (',img', True),
            (',img hd', True),
            (',img hd flux-pro a cat', True),
            (',img show dm a cat', True),
            (',img 4k turbo show dm a beautiful sunset', True),
            # order-independent: flags before options
            (',img show hd a cat', True),
            (',img dm show turbo 4k a sunset', True),
        ],
    )
    def test_matches(self, text, expected):
        assert self.parser.matches(text) == expected

    def test_parse_options_flags_rest(self):
        result = self.parser.parse(',img hd flux-pro show dm a beautiful cat')
        assert result.options.get('resolution') == 'hd'
        assert result.options.get('model') == 'flux-pro'
        assert result.flags == {'show', 'dm'}
        assert result.rest == 'a beautiful cat'

    def test_parse_only_prompt(self):
        result = self.parser.parse(',img a beautiful cat')
        assert len(result.options) == 0
        assert len(result.flags) == 0
        assert result.rest == 'a beautiful cat'

    def test_parse_no_args(self):
        result = self.parser.parse(',img')
        assert result.rest == ''


class TestCommandWithPatternOption:
    def setup_method(self):
        self.parser = CommandParser(
            CommandConfig(
                name='áudio',
                options=[OptionDef(name='lang', pattern=r'[A-Za-z]{2}-[A-Za-z]{2}')],
                flags=['show', 'dm'],
                args=ArgType.OPTIONAL,
            )
        )

    @pytest.mark.parametrize(
        ('text', 'expected'),
        [
            (',áudio', True),
            (',audio', True),
            (',áudio pt-BR hello', True),
            (',audio en-US show dm hello', True),
        ],
    )
    def test_matches(self, text, expected):
        assert self.parser.matches(text) == expected

    def test_parse_pattern_option(self):
        result = self.parser.parse(',áudio pt-BR hello world')
        assert result.options.get('lang') == 'pt-BR'
        assert result.rest == 'hello world'

    def test_parse_no_lang(self):
        result = self.parser.parse(',áudio hello world')
        assert len(result.options) == 0
        assert result.rest == 'hello world'


class TestCommandWithSpacedPatternOption:
    def setup_method(self):
        self.parser = CommandParser(
            CommandConfig(name='filme', options=[OptionDef(name='top', pattern=r'top\s?\d+')])
        )

    @pytest.mark.parametrize('text', [',filme top5', ',filme top 5', ',filme TOP 5'])
    def test_matches_with_or_without_space(self, text):
        assert self.parser.matches(text) is True

    @pytest.mark.parametrize('text', [',filme top5', ',filme top 5'])
    def test_parses_the_number(self, text):
        assert self.parser.parse(text).number('top') == 5

    def test_missing_option_is_zero(self):
        assert self.parser.parse(',filme').number('top') == 0


class TestCommandWithAnOptionOfAnyValue:
    def test_the_option_takes_nothing_from_the_command_line(self):
        parser = CommandParser(CommandConfig(name='filme', options=[OptionDef(name='title')]))

        assert parser.matches(', filme')
        assert not parser.matches(', filmes')
        assert parser.parse(', filme').options == {}


class TestCommandWithNameContainingSpace:
    def setup_method(self):
        self.parser = CommandParser(CommandConfig(name='rule 34', flags=['show', 'dm']))

    @pytest.mark.parametrize(
        ('text', 'expected'),
        [
            (',rule 34', True),
            (',rule 34 show', True),
            (',rule 34 show dm', True),
            (', rule 34', True),
            (',rule34', True),
            (',rule', False),
        ],
    )
    def test_matches(self, text, expected):
        assert self.parser.matches(text) == expected

    def test_parse(self):
        result = self.parser.parse(',rule 34 show dm')
        assert result.command_name == 'rule 34'
        assert result.flags == {'show', 'dm'}


class TestCommandWithArgsPattern:
    def setup_method(self):
        self.parser = CommandParser(
            CommandConfig(
                name='ban',
                args=ArgType.OPTIONAL,
                args_pattern=r'^(?:@\d+(?:\s+@\d+)*)?$',
                group_only=True,
            )
        )

    @pytest.mark.parametrize(
        ('text', 'expected'),
        [
            (',ban', True),
            (',ban @123', True),
            (',ban @123 @456', True),
            (',ban hello', False),
        ],
    )
    def test_matches(self, text, expected):
        assert self.parser.matches(text) == expected


class TestCommandGroupOnly:
    def setup_method(self):
        self.parser = CommandParser(CommandConfig(name='adm', group_only=True))

    def test_still_matches(self):
        assert self.parser.matches(',adm') is True


class TestCommandWithRequiredArgs:
    def setup_method(self):
        self.parser = CommandParser(
            CommandConfig(
                name='fuck',
                args=ArgType.REQUIRED,
                args_pattern=r'^@\d+\s*$',
                group_only=True,
            )
        )

    @pytest.mark.parametrize(
        ('text', 'expected'),
        [
            (',fuck @123', True),
            (',fuck', False),
            (',fuck hello', False),
        ],
    )
    def test_matches(self, text, expected):
        assert self.parser.matches(text) == expected


class TestCommandWithMultipleOptions:
    def setup_method(self):
        self.parser = CommandParser(
            CommandConfig(
                name='bíblia',
                options=[
                    OptionDef(name='lang', values=['pt', 'en']),
                    OptionDef(
                        name='version',
                        values=['nvi', 'ra', 'acf', 'kjv', 'bbe', 'apee', 'rvr'],
                    ),
                ],
                args=ArgType.OPTIONAL,
            )
        )

    @pytest.mark.parametrize(
        ('text', 'expected'),
        [
            (',bíblia', True),
            (',biblia', True),
            (',bíblia pt nvi', True),
            (',biblia en kjv Genesis 1:1', True),
            # order-independent: version before lang
            (',bíblia nvi pt Genesis 1:1', True),
        ],
    )
    def test_matches(self, text, expected):
        assert self.parser.matches(text) == expected

    def test_parse_options_and_rest(self):
        result = self.parser.parse(',bíblia pt nvi Genesis 1:1')
        assert result.options.get('lang') == 'pt'
        assert result.options.get('version') == 'nvi'
        assert result.rest == 'Genesis 1:1'

    def test_parse_no_options(self):
        result = self.parser.parse(',bíblia')
        assert len(result.options) == 0
        assert result.rest == ''


class TestDuplicateOptionFlag:
    def setup_method(self):
        self.parser = CommandParser(
            CommandConfig(
                name='test',
                options=[OptionDef(name='type', values=['a', 'b'])],
                flags=['show', 'dm'],
            )
        )

    def test_duplicate_option_uses_first(self):
        result = self.parser.parse(',test a a extra')
        assert result.options.get('type') == 'a'

    def test_duplicate_flag_uses_first(self):
        result = self.parser.parse(',test show show')
        assert 'show' in result.flags


class TestCommandsWithOptions:
    @pytest.mark.parametrize(
        ('command', 'text', 'options', 'rest'),
        [
            (
                wired(StickerCommand),
                ',stic https://example.org/video.mp4 crop',
                {'type': 'crop'},
                'https://example.org/video.mp4',
            ),
            (
                wired(StickerCommand),
                ',stic crop https://example.org/video.mp4',
                {'type': 'crop'},
                'https://example.org/video.mp4',
            ),
            (
                wired(StickerCommand),
                ',stic https://example.org/video.mp4 circle 50% 5s',
                {'type': 'circle', 'quality': '50%', 'duration': '5s'},
                'https://example.org/video.mp4',
            ),
            (wired(StickerCommand), ',stic type crop', {'type': 'crop'}, ''),
            (wired(TorahCommand), ',torá Genesis 1:1 pt', {'lang': 'pt'}, 'Genesis 1:1'),
            (wired(LotteryCommand), ',bicho rio ppt', {'regiao': 'rio'}, 'ppt'),
            (wired(CurrencyCommand), ',moeda 100 dólar', {}, '100 dólar'),
            (AudioCommand(), ',áudio pt-BR olá mundo', {'lang': 'pt-BR'}, 'olá mundo'),
            (wired(MyAnimeListCommand), ',anime top 5', {'top': 'top 5'}, ''),
            (wired(MyAnimeListCommand), ',manga pop 10', {'pop': 'pop 10'}, ''),
            (wired(MovieSeriesCommand), ',filme top 5', {'top': 'top 5'}, ''),
            (wired(MovieSeriesCommand), ',série pop', {'pop': 'pop'}, ''),
            (wired(FootballPlayerCommand), ',jogador top 3 br', {'top': 'top 3', 'liga': 'br'}, ''),
            (wired(FootballTeamCommand), ',time pl top 10', {'liga': 'pl', 'top': 'top 10'}, ''),
            (wired(FootballStandingsCommand), ',tabela br', {'liga': 'br'}, ''),
            (wired(GameCommand), ',game igdb', {'source': 'igdb'}, ''),
            (MenuCommand(CommandRegistry()), ',menu grupo', {'section': 'grupo'}, ''),
            (wired(PuppyCommand), ',puppy cat', {'tipo': 'cat'}, ''),
            (wired(QuranCommand), ',alcorão ar', {'lang': 'ar'}, ''),
        ],
    )
    def test_parses_options_and_keeps_the_rest(self, command, text, options, rest):
        result = command.parser.parse(text)

        assert result.options == options
        assert result.rest == rest
