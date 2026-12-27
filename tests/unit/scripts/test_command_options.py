import json
from pathlib import Path

import pytest

from bot.composition.commands import register_all_commands
from bot.data.bot.languages import LANGUAGES
from bot.data.bot.web_chat import WEB_COMMANDS
from bot.data.fun.horoscope import SIGN_LOOKUP
from bot.data.info.currency import ASSET_NAMES, ROBUX
from bot.data.info.market_map import MARKET_NAMES, PERIOD_NAMES
from bot.data.media.deezer_genres import DEEZER_GENRES
from bot.domain.parsers.command_parser import CommandParser
from bot.settings import Settings

OPTIONS = json.loads(Path('web/src/commands/options.json').read_text(encoding='utf-8'))
COMMANDS = {
    command.config.name: command.config
    for command in register_all_commands(Settings.model_construct()).registry.get_all()
}
# These take free text, and look the value up in a table of their own.
LOOKED_UP = {
    'horóscopo': SIGN_LOOKUP,
    'moeda': {*ASSET_NAMES, ROBUX.casefold()},
    'música': DEEZER_GENRES,
    'screener': {*MARKET_NAMES, *PERIOD_NAMES},
}

OFFERED = [
    (name, option.get('before', '') + value['value'])
    for name, options in OPTIONS.items()
    for option in options
    for value in option.get('values', [{'value': option.get('hint')}])
]


def test_the_bot_speaks_every_language_offered():
    [_, language] = OPTIONS['áudio']

    assert {value['value'] for value in language['values']} <= LANGUAGES


def test_only_what_runs_in_the_chat_has_options():
    assert OPTIONS.keys() <= WEB_COMMANDS


@pytest.mark.parametrize(('name', 'value'), OFFERED)
def test_the_bot_takes_what_the_chat_offers(name, value):
    config = COMMANDS[name]

    parsed = CommandParser(config).parse(f',{name} {value}')

    if name in LOOKED_UP and not value.isdecimal():
        assert parsed.rest in LOOKED_UP[name]
    else:
        assert not parsed.rest or config.args_label


def test_a_sentence_keeps_its_words_before_the_language():
    parsed = CommandParser(COMMANDS['áudio']).parse(',áudio Bom dia, pessoal, hoje tem es-es')

    assert (parsed.rest, parsed.options['lang']) == ('Bom dia, pessoal, hoje tem', 'es-es')
