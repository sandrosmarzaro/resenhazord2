import pytest

from bot.domain.parsers.opgg_text import parse_opgg_text


def _value(argument: str) -> object:
    return parse_opgg_text(f'class Build: value\nBuild({argument})')['build']['value']


class TestValues:
    @pytest.mark.parametrize(
        ('argument', 'value'),
        [
            ('8112', 8112),
            ('0.52', 0.52),
            ('"Eletrocutar"', 'Eletrocutar'),
            ("'mid'", 'mid'),
            ('mid', 'mid'),
            ('', ''),
            ('[1, 2]', [1, 2]),
            ("['a', 'b (c), d']", ['a', 'b (c), d']),
            ('[sem aspas]', ['[sem aspas]']),
            ("'A, B'", 'A, B'),
            ('"Doran\'s (Ring"', "Doran's (Ring"),
            ("Kai'Sa", "Kai'Sa"),
        ],
    )
    def test_reads_each_kind(self, argument, value):
        assert _value(argument) == value


class TestNames:
    def test_a_field_without_a_name_gets_its_position(self):
        parsed = parse_opgg_text('class Build: id\nBuild(1, Runes(2), 3)')

        assert parsed == {'build': {'id': 1, 'field_1': {'field_0': 2}, 'field_2': 3}}

    def test_a_quoted_comma_does_not_shift_the_next_field(self):
        parsed = parse_opgg_text("class Player: name, wins\nPlayer('A, B', 3)")

        assert parsed == {'player': {'name': 'A, B', 'wins': 3}}

    def test_a_text_without_a_value_is_empty(self):
        assert parse_opgg_text('class Build: id') == {}
