import re

import httpx
import pytest

from bot.domain.commands.fun.lottery import LotteryCommand
from bot.domain.models.contents.message import TextContent
from tests.factories.command_data import GroupCommandDataFactory
from tests.wiring import wired


@pytest.fixture
def command():
    return wired(LotteryCommand)


class TestMatches:
    @pytest.mark.parametrize(
        ('text', 'expected'),
        [
            (', bicho', True),
            (',bicho', True),
            (', BICHO', True),
            (', bicho ptn', True),
            (', bicho cor', True),
            ('  , bicho  ', True),
            ('bicho', False),
            ('hello', False),
            (', bicho invalid', False),
        ],
    )
    def test_matches(self, command, text, expected):
        assert command.parser.matches(text) is expected


class TestRun:
    URL = 'https://www.eojogodobicho.com/deu-no-poste.html'
    SAMPLE_HTML = """
<div id="bloco-PTN">
    <span class="status-publicado"></span>
    <table class="dnp-table">
        <tbody>
            <tr>
                <td>1</td>
                <td class="dnp-milhar">1234</td>
                <td><a>10</a></td>
                <td><a>Coelho</a></td>
            </tr>
            <tr>
                <td>2</td>
                <td class="dnp-milhar">5678</td>
                <td><a>5</a></td>
                <td><a>Cachorro</a></td>
            </tr>
        </tbody>
    </table>
</div>
<div id="bloco-COR">
    <span class="status-pendente"></span>
</div>
"""

    @pytest.mark.anyio
    async def test_returns_latest_published_draw(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=', bicho')
        respx_mock.get(self.URL).mock(return_value=httpx.Response(200, text=self.SAMPLE_HTML))
        messages = await command.run(data)

        assert len(messages) == 1
        assert isinstance(messages[0].content, TextContent)
        text = messages[0].content.text
        assert 'PTN 18h' in text
        assert '1234' in text
        assert 'Coelho' in text

    @pytest.mark.anyio
    async def test_returns_specific_draw_by_arg(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=', bicho ptn')
        respx_mock.get(self.URL).mock(return_value=httpx.Response(200, text=self.SAMPLE_HTML))
        messages = await command.run(data)

        text = messages[0].content.text
        assert 'PTN 18h' in text

    @pytest.mark.anyio
    async def test_unpublished_draw_returns_pending_message(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=', bicho cor')
        respx_mock.get(self.URL).mock(return_value=httpx.Response(200, text=self.SAMPLE_HTML))
        messages = await command.run(data)

        text = messages[0].content.text
        assert 'ainda não foi publicado' in text

    @pytest.mark.anyio
    async def test_unknown_draw_returns_no_draw_message(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=', bicho xablau')
        respx_mock.get(self.URL).mock(return_value=httpx.Response(200, text=self.SAMPLE_HTML))
        messages = await command.run(data)

        assert messages[0].content.text == 'Nenhum sorteio publicado ainda hoje. 🎲'

    @pytest.mark.anyio
    async def test_error_returns_error_message(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=', bicho')
        respx_mock.get(self.URL).mock(side_effect=Exception('Network error'))
        messages = await command.run(data)

        assert 'Erro' in messages[0].content.text


class TestYesterdayFallback:
    URL = 'https://www.eojogodobicho.com/deu-no-poste.html'
    YESTERDAY_URL_PATTERN = re.compile(
        r'https://www\.eojogodobicho\.com/resultados/rio/resultados-do-bicho-\d{2}-\d{2}-\d{4}\.html'
    )
    NO_PUBLISHED_HTML = '<div id="bloco-PPT"><span class="status-pendente"></span></div>'
    YESTERDAY_HTML = """
<div id="bloco-COR">
    <span class="status-publicado"></span>
    <table class="dnp-table">
        <tbody>
            <tr>
                <td>1</td>
                <td class="dnp-milhar">9999</td>
                <td><a>3</a></td>
                <td><a>Burro</a></td>
            </tr>
        </tbody>
    </table>
</div>
"""

    @pytest.mark.anyio
    async def test_falls_back_to_yesterday_when_no_today_draws(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=', bicho')
        respx_mock.get(self.URL).mock(return_value=httpx.Response(200, text=self.NO_PUBLISHED_HTML))
        respx_mock.get(url__regex=self.YESTERDAY_URL_PATTERN).mock(
            return_value=httpx.Response(200, text=self.YESTERDAY_HTML)
        )

        messages = await command.run(data)

        text = messages[0].content.text
        assert 'Coruja 21h' in text
        assert '(ontem)' in text
        assert '9999' in text
        assert 'Burro' in text

    @pytest.mark.anyio
    async def test_shows_no_draws_message_when_yesterday_also_empty(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=', bicho')
        respx_mock.get(self.URL).mock(return_value=httpx.Response(200, text=self.NO_PUBLISHED_HTML))
        respx_mock.get(url__regex=self.YESTERDAY_URL_PATTERN).mock(
            return_value=httpx.Response(200, text=self.NO_PUBLISHED_HTML)
        )

        messages = await command.run(data)

        assert 'Nenhum sorteio publicado' in messages[0].content.text

    @pytest.mark.anyio
    async def test_shows_no_draws_message_when_yesterday_fetch_fails(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=', bicho')
        respx_mock.get(self.URL).mock(return_value=httpx.Response(200, text=self.NO_PUBLISHED_HTML))
        respx_mock.get(url__regex=self.YESTERDAY_URL_PATTERN).mock(
            side_effect=httpx.HTTPError('Network error')
        )

        messages = await command.run(data)

        assert 'Nenhum sorteio publicado' in messages[0].content.text

    @pytest.mark.anyio
    async def test_no_fallback_when_specific_arg_given(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=', bicho ppt')
        respx_mock.get(self.URL).mock(return_value=httpx.Response(200, text=self.NO_PUBLISHED_HTML))

        messages = await command.run(data)

        text = messages[0].content.text
        assert 'ainda não foi publicado' in text
        assert respx_mock.calls.call_count == 1


class TestRegion:
    SP_URL = 'https://www.eojogodobicho.com/resultado-jogo-bicho-sao-paulo.html'
    PENDING_CARD = """
<div class="dnp-result-card" id="resultado-sp-10">
    <div class="dnp-result-header">
        <h3>Resultado do PTSP 10h de hoje</h3><span class="status-pendente"></span>
    </div>
</div>
"""
    PUBLISHED_CARD = """
<div class="dnp-result-card" id="{card_id}">
    <div class="dnp-result-header">
        <h3>Resultado do PTSP 8h de {day}</h3><span class="status-publicado"></span>
    </div>
    <table class="dnp-table">
        <tbody>
            <tr>
                <td>1º</td>
                <td class="dnp-milhar">4935</td>
                <td><a>09</a></td>
                <td><a>Cobra</a></td>
            </tr>
        </tbody>
    </table>
</div>
"""

    @pytest.mark.anyio
    async def test_returns_latest_draw_of_the_region(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=', bicho sp')
        html = self.PENDING_CARD + self.PUBLISHED_CARD.format(card_id='resultado-sp-08', day='hoje')
        respx_mock.get(self.SP_URL).mock(return_value=httpx.Response(200, text=html))

        messages = await command.run(data)

        text = messages[0].content.text
        assert '*Jogo do Bicho — PTSP 8h*\n' in text
        assert '4935 · 🐍 *Cobra* (grupo 9)' in text

    @pytest.mark.anyio
    async def test_prefers_the_first_published_card(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=', bicho sp')
        html = self.PUBLISHED_CARD.format(
            card_id='resultado-sp-08', day='hoje'
        ) + self.PUBLISHED_CARD.format(card_id='anterior-sp-08', day='ontem')
        respx_mock.get(self.SP_URL).mock(return_value=httpx.Response(200, text=html))

        messages = await command.run(data)

        assert '(ontem)' not in messages[0].content.text

    @pytest.mark.anyio
    async def test_marks_a_draw_from_yesterday(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=', bicho sp')
        html = self.PENDING_CARD + self.PUBLISHED_CARD.format(card_id='anterior-sp-08', day='ontem')
        respx_mock.get(self.SP_URL).mock(return_value=httpx.Response(200, text=html))

        messages = await command.run(data)

        assert '*Jogo do Bicho — PTSP 8h* (ontem)' in messages[0].content.text

    @pytest.mark.anyio
    async def test_shows_no_draws_message_when_none_published(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=', bicho sp')
        respx_mock.get(self.SP_URL).mock(return_value=httpx.Response(200, text=self.PENDING_CARD))

        messages = await command.run(data)

        assert 'Nenhum sorteio publicado' in messages[0].content.text

    @pytest.mark.anyio
    async def test_rejects_a_rio_draw_time_in_another_region(self, command, respx_mock):
        data = GroupCommandDataFactory.build(text=', bicho sp ptn')

        messages = await command.run(data)

        assert 'só do Rio' in messages[0].content.text
        assert respx_mock.calls.call_count == 0
