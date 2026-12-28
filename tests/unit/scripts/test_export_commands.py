import json
from pathlib import Path

from scripts.export_commands import render


def test_the_site_has_the_current_commands():
    committed = Path('web/src/commands/commands.json').read_text(encoding='utf-8')

    assert committed == render(), 'Run `uv run task web:commands`'


def test_leaves_out_what_is_adult_internal_or_only_for_devs():
    names = {command['name'] for command in json.loads(render())}

    assert names.isdisjoint({'porno', 'hentai', 'rule 34', 'fuck', 'bug', 'dev', 'drive'})
    assert {'dl', 'stic', 'config'} <= names
