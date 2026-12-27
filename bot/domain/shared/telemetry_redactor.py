import hashlib
import hmac
import re
import reprlib
import secrets
from typing import ClassVar

from bot.data.telemetry.secret_patterns import (
    NAME_PATTERN,
    NEXT_VALUE,
    PHONE_MIN_DIGITS,
    QUERY_PATTERN,
    REDACTED,
    SECRET_PATTERNS,
    URL_PATTERN,
    VALUE_PATTERN,
)
from bot.data.telemetry.telemetry_privacy import SECRET_NAME_PARTS


class _RedactingRepr(reprlib.Repr):
    # reprlib cuts a bytes repr only after building it, and a video buffer is megabytes.
    def repr_bytes(self, value: bytes, _level: int) -> str:
        return f'<{len(value)} bytes>'

    # reprlib's cut could split a name from its secret, so the string is redacted first.
    def repr_str(self, value: str, _level: int) -> str:
        redacted = TelemetryRedactor.text(value[: TelemetryRedactor.MAX_INPUT_CHARS])
        return repr(redacted)[: self.maxstring]


class TelemetryRedactor:
    """Keeps credentials and chat identities out of anything a public issue shows.

    Identities are hashed with a key drawn at startup: a plain hash of a phone number
    is reversed by enumerating numbers, a keyed one is not. The same id hashes the
    same for the life of the process, which covers every id in one record.

    Every pattern runs in linear time: a token can only start where the previous
    character can't continue it, and its quantifiers are possessive, so an input
    crafted to backtrack costs one pass.
    """

    MAX_CHARS: ClassVar[int] = 300
    # Redacted before the cut, so the cut never splits a secret.
    MAX_INPUT_CHARS: ClassVar[int] = 4096
    HASH_CHARS: ClassVar[int] = 10
    _KEY: ClassVar[bytes] = secrets.token_bytes(32)
    # Bounded, so a huge value never becomes a huge text.
    _REPR: ClassVar[reprlib.Repr] = _RedactingRepr(maxstring=1024, maxother=1024, maxlevel=2)
    # A WhatsApp id, an old group id, or digits that read as a phone number.
    _IDENTITY: ClassVar[re.Pattern[str]] = re.compile(
        r'(?<!\d)(?:\d++-\d++@g\.us'
        r'|\d{6,}+(?::\d++)?@(?:s\.whatsapp\.net|lid|g\.us|c\.us)'
        r'|\+?\d[\d\s().-]{8,}\d)'
    )

    @classmethod
    def text(cls, value: str) -> str:
        value = URL_PATTERN.sub(cls._strip_url, value)
        value = QUERY_PATTERN.sub(f'?{REDACTED}', value)
        for pattern, replacement in SECRET_PATTERNS:
            value = pattern.sub(replacement, value)
        value = cls._hide_named_values(value)
        return cls._IDENTITY.sub(cls._hash_identity, value)

    @classmethod
    def identity(cls, value: str) -> str:
        digest = hmac.new(cls._KEY, value.encode(), hashlib.sha256).hexdigest()
        return digest[: cls.HASH_CHARS]

    @classmethod
    def value(cls, value: object) -> str:
        shown = value if isinstance(value, str) else cls._REPR.repr(value)
        return cls.text(shown[: cls.MAX_INPUT_CHARS])[: cls.MAX_CHARS]

    @classmethod
    def _strip_url(cls, match: re.Match[str]) -> str:
        # Up to the last @, so a password that holds @, :, ? or # goes whole.
        scheme, rest = match.groups()
        authority, slash, path = rest.partition('/')
        if '@' in authority:
            authority = f'{REDACTED}@{authority.rpartition("@")[2]}'
        rest = authority + slash + path
        for mark in '?#':
            head, found, _ = rest.partition(mark)
            rest = head + (f'{mark}{REDACTED}' if found else '')
        return scheme + rest

    @classmethod
    def _hide_named_values(cls, text: str) -> str:
        shown, end = [], 0
        while name := NAME_PATTERN.search(text, end):
            shown.append(text[end : name.end()])
            # A value that isn't hidden is scanned next, since it can hold a secret pair.
            end = name.end()
            if cls._is_secret(name) and (value := VALUE_PATTERN.prefixmatch(text, end)):
                quote = value[0][0] if value[0][0] in '"\'' else ''
                shown.append(f'{quote}{REDACTED}{quote}')
                end = cls._end_of_secret(text, value)
        return ''.join([*shown, text[end:]])

    @classmethod
    def _end_of_secret(cls, text: str, value: re.Match[str]) -> int:
        while following := cls._value_after_swallowed_name(text, value):
            value = following
        return value.end()

    # In `"token:" password="x"` token's value swallows the next name, so x is hidden with it.
    @classmethod
    def _value_after_swallowed_name(cls, text: str, value: re.Match[str]) -> re.Match[str] | None:
        content_end = value.end() - value[0].endswith(('"', "'"))
        names = NAME_PATTERN.finditer(text, value.start(), content_end)
        if not any(one.end() == content_end and cls._is_secret(one) for one in names):
            return None
        following = NEXT_VALUE.prefixmatch(text, content_end)
        # The closing quote alone is no value.
        return following if following and following.end() > value.end() else None

    @staticmethod
    def _is_secret(name: re.Match[str]) -> bool:
        return any(part in name[1].lower() for part in SECRET_NAME_PARTS)

    @classmethod
    def _hash_identity(cls, match: re.Match[str]) -> str:
        found = match.group()
        # A date or a short count matches the phone shape with too few digits to dial.
        if '@' not in found and sum(char.isdigit() for char in found) < PHONE_MIN_DIGITS:
            return found
        return f'<id:{cls.identity(found)}>'
