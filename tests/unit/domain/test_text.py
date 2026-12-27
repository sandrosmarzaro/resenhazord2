import pytest

from bot.domain.shared.text import signed_percent


class TestSignedPercent:
    @pytest.mark.parametrize(
        ('value', 'expected'),
        [(1.234, '+1,23%'), (-4.071, '-4,07%'), (0, '+0,00%'), (125.4, '+125,40%')],
    )
    def test_writes_the_sign_and_a_decimal_comma(self, value, expected):
        assert signed_percent(value) == expected
