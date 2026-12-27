import pytest

from bot.domain.parsers.bicho_page import parse_draws, parse_latest

ROW = '<tr><td>1</td><td class="dnp-milhar">1234</td><td><a>10</a></td><td><a>Coelho</a></td></tr>'
BLANK_ROWS = [
    '<tr></tr>',
    '<tr><td>1</td><td class="dnp-milhar"></td><td><a>10</a></td><td><a>Coelho</a></td></tr>',
    '<tr><td>1</td><td class="dnp-milhar">1234</td><td></td><td>-</td></tr>',
]


def _page(table: str) -> str:
    return f'<div id="bloco-PTN"><span class="status-publicado"></span>{table}</div>'


def _prizes(html: str) -> list[dict]:
    return next(draw['prizes'] for draw in parse_draws(html) if draw['id'] == 'PTN')


class TestParseDraws:
    @pytest.mark.parametrize('blank', BLANK_ROWS)
    def test_a_row_still_without_its_result_is_left_out(self, blank):
        table = f'<table class="dnp-table"><tbody>{blank}{ROW}</tbody></table>'

        assert [prize['milhar'] for prize in _prizes(_page(table))] == ['1234']

    def test_a_published_draw_may_have_no_table(self):
        assert _prizes(_page('')) == []


class TestParseLatest:
    def test_a_page_with_nothing_published_has_no_draw(self):
        assert parse_latest('<div class="dnp-result-card"><h3>x</h3></div>') is None
