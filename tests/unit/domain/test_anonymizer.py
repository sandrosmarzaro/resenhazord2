import pytest

from bot.domain.services.anonymizer import anonymize


class TestAnonymize:
    @pytest.mark.parametrize(
        ('text', 'scrubbed'),
        [
            ('baixa https://x.com/ana/status/1?s=2 aí', 'baixa [link] aí'),
            ('baixa WWW.site.com', 'baixa [link]'),
            ('entra em wa.me/5511999998888', 'entra em [link]'),
            ('olha anasilva.com.br', 'olha [link]'),
            ('manda pra ana.silva+bot@mail.com.br hoje', 'manda pra [email] hoje'),
            ('bane 5511999998888:12@s.whatsapp.net', 'bane [pessoa]'),
            ('bane 123456@lid e 1203-99@g.us', 'bane [pessoa] e [pessoa]'),
            ('bane @5511999998888', 'bane [pessoa]'),
            ('bane @ana.silva', 'bane [pessoa]'),
            ('bane @\u2068Ana Silva\u2069 agora', 'bane [pessoa] agora'),
            ('bane <@!123> e <@&45> no <#67>', 'bane [pessoa] e [pessoa] no [pessoa]'),
            ('liga pra +55 (11) 99999-8888', 'liga pra [telefone]'),
            ('liga pra (11) 99999.8888', 'liga pra [telefone]'),
            ('zap5511999998888', 'zap[telefone]'),
            ('liga 9999\u200b98888', 'liga [telefone]'),
        ],
    )
    def test_hides_who_the_text_names(self, text, scrubbed):
        assert anonymize(text) == scrubbed

    @pytest.mark.parametrize('text', ['joga 2d20 aí', 'jogos de 26/12/2026', 'música do ano 1999'])
    def test_keeps_what_names_nobody(self, text):
        assert anonymize(text) == text

    @pytest.mark.parametrize('mention', ['@resenhazord', '@5511999998888', '<@123>'])
    def test_drops_the_call_to_the_bot(self, mention):
        assert anonymize(f'{mention} toca rock') == 'toca rock'

    def test_leaves_one_printable_line(self):
        assert anonymize('toca\n\n rock\x00\t aí ') == 'toca rock aí'

    def test_hides_a_name_the_limit_cuts_in_half(self):
        text = f'{"a" * 1980} @\u2068Ana Silva Souza Lima\u2069'

        assert anonymize(text) == f'{"a" * 1980} [pessoa]'

    def test_stops_at_what_the_agent_reads(self):
        assert len(anonymize('a' * 5000)) == 2000
