from pathlib import Path

from scripts.export_openapi import render


def test_the_front_types_come_from_the_current_api():
    committed = Path('web/openapi.json').read_text(encoding='utf-8')

    assert committed == render(), 'Run `uv run task web:types`'
