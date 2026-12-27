import json

import pytest

from bot.application.agent.text_tool_call import read_tool_call

_TOOLS = frozenset({'placar', 'clarify'})


class TestReadToolCall:
    @pytest.mark.parametrize(
        'content',
        [
            '{"name": "placar", "arguments": {"now": true}}',
            '{"name": "placar", "arguments": "{\\"now\\": true}"}',
            '{"name": "placar", "parameters": {"now": true}}',
            '{"function": {"name": "placar", "arguments": {"now": true}}}',
            '[{"name": "placar", "arguments": {"now": true}}]',
            '```json\n{"name": "placar", "arguments": {"now": true}}\n```',
            'placar(now=True)',
            '`placar(now=true)`',
        ],
    )
    def test_reads_every_written_form(self, content):
        call = read_tool_call(content, _TOOLS)

        assert call is not None
        assert call['name'] == 'placar'
        assert json.loads(call['arguments']) == {'now': True}

    def test_reads_a_quoted_argument_with_commas_and_parentheses(self):
        call = read_tool_call('clarify(question="Qual liga (br, eng)?")', _TOOLS)

        assert call == {
            'name': 'clarify',
            'arguments': json.dumps({'question': 'Qual liga (br, eng)?'}),
        }

    @pytest.mark.parametrize(
        'content',
        [
            '',
            'oi, tudo bem?',
            ',placar',
            '{"name": "rm", "arguments": {}}',
            '{"name": ["placar"]}',
            '{"name": "placar", "arguments": "not json"}',
            '{"name": "placar", "arguments": [1]}',
            '{"placar": 1}',
            '[]',
            '3',
            'rm(now=True)',
            'placar(now=other)',
            'placar(',
            'placar(now=b"x")',
            'placar(now={[]: 1})',
            'a.placar(now=True)',
        ],
    )
    def test_text_that_is_no_known_tool_call_is_none(self, content):
        assert read_tool_call(content, _TOOLS) is None
