"""Compiles a CommandConfig into the regex used for matching command text."""

import re

from bot.domain.models.command.config import ArgType, CommandConfig

_METACHARS = re.compile(r'[.*+?^${}()|[\]\\]')
_NON_ASCII = re.compile(r'[^\x00-\x7f]')
_INTERNAL_WHITESPACE = re.compile(r'\s+')


def build_pattern(config: CommandConfig) -> re.Pattern[str]:
    parts: list[str] = [r'^\s*,\s*', name_alternation(config)]
    token_alt = _token_alternation(config)
    if token_alt:
        parts.append(f'(?:\\s+(?:{token_alt}))*')
    parts.append(_args_segment(config))
    return re.compile(''.join(parts), re.IGNORECASE)


def name_alternation(config: CommandConfig) -> str:
    patterns = [name_pattern(name) for name in sorted_names(config)]
    if len(patterns) == 1:
        return patterns[0]
    return f'(?:{"|".join(patterns)})'


def sorted_names(config: CommandConfig) -> list[str]:
    return sorted(config.names, key=len, reverse=True)


def name_pattern(name: str) -> str:
    return _INTERNAL_WHITESPACE.sub(r'\\s*', escape(name))


def escape(text: str) -> str:
    escaped = _METACHARS.sub(r'\\\g<0>', text)
    return _NON_ASCII.sub('.', escaped)


def _token_alternation(config: CommandConfig) -> str:
    alternatives: list[str] = []
    for opt in config.options:
        if opt.values:
            values = sorted(opt.values, key=len, reverse=True)
            alternatives.append(f'(?:{"|".join(escape(v) for v in values)})')
        elif opt.pattern:
            alternatives.append(f'(?:{opt.pattern})')
    alternatives.extend(escape(flag) for flag in config.flags)
    return '|'.join(alternatives)


def _args_segment(config: CommandConfig) -> str:
    if config.args == ArgType.NONE:
        return r'\s*$'
    if config.args_pattern:
        stripped = _strip_anchors(config.args_pattern)
        return f'\\s*{stripped}\\s*$'
    if config.args == ArgType.REQUIRED:
        return r'\s+.+'
    return r'(?:\s+.*)?$'


def _strip_anchors(pattern: str) -> str:
    return pattern.removeprefix('^').removesuffix('$')
