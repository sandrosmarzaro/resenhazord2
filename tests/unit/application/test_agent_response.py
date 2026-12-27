import pytest

from bot.application.agent.agent_response import AgentResponseTranslator
from bot.domain.models.command.command_data import CommandData
from bot.domain.shared.command_registry import CommandRegistry


@pytest.fixture
def translator() -> AgentResponseTranslator:
    return AgentResponseTranslator(CommandRegistry())


class TestTranslateBasics:
    @pytest.mark.anyio
    async def test_simple_flag_argument(self, translator):
        data = _data('@resenhazord ver placar')

        result = translator.translate(data, 'placar', '{"now": true}')

        assert result.text == ',placar now'

    @pytest.mark.anyio
    async def test_text_args_appended_after_flags(self, translator):
        data = _data('@resenhazord áudio')

        result = translator.translate(data, 'áudio', '{"args": "hello world"}')

        assert result.text == ',áudio hello world'

    @pytest.mark.anyio
    async def test_flags_and_args_combined(self, translator):
        data = _data('@resenhazord áudio')

        result = translator.translate(data, 'áudio', '{"dm": true, "args": "test text"}')

        assert 'dm' in result.text
        assert 'test text' in result.text

    @pytest.mark.anyio
    async def test_false_flags_omitted(self, translator):
        data = _data('@resenhazord teste')

        result = translator.translate(data, 'test', '{"verbose": false, "debug": true}')

        assert result.text == ',test debug'

    @pytest.mark.anyio
    async def test_empty_arguments(self, translator):
        data = _data('@resenhazord ola')

        result = translator.translate(data, 'oi', '')

        assert result.text == ',oi'

    @pytest.mark.anyio
    async def test_command_key_filtered_from_arguments(self, translator):
        data = _data(
            '@resenhazord ver tabela do brasil',
            jid='test@g.us',
            is_group=True,
        )

        result = translator.translate(data, 'tabela', '{"command": "tabela", "liga": "br"}')

        assert 'command' not in result.text
        assert ',tabela' in result.text
        assert 'br' in result.text


class TestTranslateDmRedirect:
    @pytest.mark.anyio
    async def test_dm_keyword_redirects_to_sender_in_group(self, translator):
        data = _data(
            '@resenhazord ver placar privado',
            jid='test@g.us',
            sender_jid='user@s.whatsapp.net',
            is_group=True,
        )

        result = translator.translate(data, 'placar', '{"now": true}')

        assert result.jid == 'user@s.whatsapp.net'
        assert result.is_group is True

    @pytest.mark.anyio
    async def test_dm_keyword_ignored_outside_group(self, translator):
        data = _data(
            '@resenhazord ver placar privado',
            jid='user@s.whatsapp.net',
            sender_jid='user@s.whatsapp.net',
            is_group=False,
        )

        result = translator.translate(data, 'placar', '{"now": true}')

        assert result.jid == 'user@s.whatsapp.net'


class TestTranslateNormalisation:
    @pytest.mark.anyio
    async def test_strips_double_dash_prefix_from_flags(self, translator):
        data = _data(
            '@resenhazord ver tabela br g4',
            jid='test@g.us',
            sender_jid='user@s.whatsapp.net',
            is_group=True,
        )

        result = translator.translate(data, 'tabela', '{"g4": true}')

        assert 'g4' in result.text
        assert '--' not in result.text

    @pytest.mark.anyio
    async def test_preserves_media_fields(self, translator):
        data = CommandData(
            text='make sticker',
            jid='test@g.us',
            sender_jid='test@s.whatsapp.net',
            media_type='image',
            media_source='https://example.com/image.jpg',
            media_is_animated=False,
        )

        result = translator.translate(data, 'stic', '')

        assert result.text == ',stic'
        assert result.media_type == 'image'
        assert result.media_source == 'https://example.com/image.jpg'


class TestComposeCommandText:
    @pytest.mark.anyio
    async def test_invalid_json_falls_back_to_empty_args(self, translator):
        data = _data('@resenhazord teste')

        result = translator.translate(data, 'test', 'not valid json')

        assert result.text == ',test'

    @pytest.mark.anyio
    async def test_non_string_option_values_cast_to_str(self, translator):
        data = _data('@resenhazord teste')

        result = translator.translate(data, 'test', '{"count": 42}')

        assert '42' in result.text

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('quoted', 'expected'),
        [("'hello'", 'hello'), ('\\"hello\\"', 'hello'), ("'copo d'água'", "copo d'água")],
    )
    async def test_strips_quotes_around_the_args(self, translator, quoted, expected):
        data = _data('@resenhazord teste')

        result = translator.translate(data, 'test', f'{{"args": "{quoted}"}}')

        assert result.text == f',test {expected}'

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('quoted', 'expected'),
        [
            ('ele disse \\"oi\\"', 'ele disse "oi"'),
            ('\\"oi\\" e \\"tchau\\"', '"oi" e "tchau"'),
            ("'oi' e 'tchau'", "'oi' e 'tchau'"),
        ],
    )
    async def test_keeps_quotes_inside_the_args(self, translator, quoted, expected):
        data = _data('@resenhazord teste')

        result = translator.translate(data, 'test', f'{{"args": "{quoted}"}}')

        assert result.text == f',test {expected}'

    @pytest.mark.anyio
    async def test_null_args_compose_the_bare_command(self, translator):
        data = _data('@resenhazord teste')

        result = translator.translate(data, 'test', '{"args": null}')

        assert result.text == ',test'


class TestDmRedirectNoComma:
    @pytest.mark.anyio
    async def test_dm_keyword_with_no_comma_prefix_still_redirects(self, translator):
        data = _data(
            '@resenhazord ver placar privado',
            jid='test@g.us',
            sender_jid='user@s.whatsapp.net',
            is_group=True,
        )

        result = translator.translate(data, 'placar', '{"now": true}')

        assert result.jid == 'user@s.whatsapp.net'


class TestResolveCommandName:
    @pytest.mark.anyio
    async def test_alias_resolves_to_canonical_name(self, mocker):
        registry = mocker.MagicMock()
        canonical = mocker.MagicMock()
        canonical.config.name = 'placar'
        registry.get_by_name.return_value = canonical

        translator = AgentResponseTranslator(registry)
        data = _data('test')

        result = translator.translate(data, 'score', '{}')

        assert result.text.startswith(',placar')

    @pytest.mark.anyio
    async def test_non_comma_text_not_resolved(self, mocker):
        registry = mocker.MagicMock()
        translator = AgentResponseTranslator(registry)

        result = translator._resolve_command_name('plain text')

        registry.get_by_name.assert_not_called()
        assert result == 'plain text'

    @pytest.mark.anyio
    async def test_unknown_alias_keeps_original(self, mocker):
        registry = mocker.MagicMock()
        registry.get_by_name.return_value = None

        translator = AgentResponseTranslator(registry)
        data = _data('test')

        result = translator.translate(data, 'unknown', '{}')

        assert result.text == ',unknown'


def _data(
    text: str,
    *,
    jid: str = 'test@g.us',
    sender_jid: str = 'test@s.whatsapp.net',
    is_group: bool = False,
) -> CommandData:
    return CommandData(text=text, jid=jid, sender_jid=sender_jid, is_group=is_group)
