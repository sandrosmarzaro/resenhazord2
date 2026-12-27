"""What a secret looks like in a text. Every pattern runs in linear time."""

import re

from bot.data.telemetry.telemetry_privacy import PROVIDER_KEY_PREFIXES

PHONE_MIN_DIGITS = 10
REDACTED = '<redacted>'
URL_PATTERN = re.compile(r'(?i)(?<![a-z0-9+.-])([a-z][a-z0-9+.-]*+://)([^\s\'"<>]*+)')
QUERY_PATTERN = re.compile(r'\?[\w.-]++=[^\s\'"<>]*+')
SECRET_PATTERNS = (
    (re.compile(r'bot\d++:[\w-]++'), f'bot{REDACTED}'),
    (re.compile(r'(?<!\d)\d{6,}+:[\w-]{30,}+'), REDACTED),
    (re.compile(r'(?i)\b(bearer|basic)\s++[\w.~+/=-]{8,}+'), rf'\1 {REDACTED}'),
    # After "bot" or "token" the credential must hold a digit, so a plain word after
    # either in a sentence stays readable.
    (
        re.compile(r'(?i)\b(bot|token)\s++(?=[\w.~+/=-]*\d)[\w.~+/=-]{8,}+'),
        rf'\1 {REDACTED}',
    ),
    # A Discord bot token: three dot-separated base64url parts.
    (re.compile(r'(?<![\w-])[\w-]{23,28}+\.[\w-]{6,7}+\.[\w-]{27,}+'), REDACTED),
    (
        re.compile(rf'(?<!\w)(?:{"|".join(map(re.escape, PROVIDER_KEY_PREFIXES))})[\w-]++'),
        REDACTED,
    ),
    (re.compile(r'\bAKIA[0-9A-Z]{16}\b'), REDACTED),
)
# A name, its separator and its value; the name is checked in Python. A quoted
# value runs to its closing quote (or the line's end), an unquoted one takes an
# auth scheme word along with the credential after it.
NAMED_VALUE = re.compile(
    r'(?<![\w-])([\w-]++)(["\']?\s*+[:=]\s*+)'
    r'(?:"[^"\n]*+"?|\'[^\'\n]*+\'?'
    r'|(?i:(?:bot|token|bearer|basic|digest)\s++)?[^"\'\s,&;}]++)'
)
