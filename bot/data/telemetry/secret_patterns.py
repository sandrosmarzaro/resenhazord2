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
    # The credential must hold a digit, so a plain word after "bot" stays readable.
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
# A name with its separator, and then its value, which may be quoted or follow an auth scheme.
NAME_PATTERN = re.compile(r'(?<![\w-])([\w-]++)\\*+["\']?\s*+[:=]\s*+\\*+')
VALUE_PATTERN = re.compile(
    r'"(?:[^"\\\n]|\\.)*+"?|\'(?:[^\'\\\n]|\\.)*+\'?'
    r'|(?i:(?:bot|token|bearer|basic|digest)\s++)?[^"\'\s,&;}]++'
)
NEXT_VALUE = re.compile(rf'[\s\\]*+(?:{VALUE_PATTERN.pattern})')
