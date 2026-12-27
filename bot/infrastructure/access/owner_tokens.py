import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import ClassVar

import jwt

from bot.domain.models.people.owner_scope import OwnerScope
from bot.infrastructure.access.session_tokens import InvalidSessionError
from bot.infrastructure.access.signing import SESSION_ALGORITHM


@dataclass(frozen=True)
class OwnerTokens:
    """The owner's session as a signed JWT, renewed by going through Access again."""

    TTL_SECONDS: ClassVar[int] = 900
    # Member sessions share the secret, so the audience keeps one from passing as the other.
    _AUDIENCE: ClassVar[str] = 'owner'

    # Sentry records local variables by their repr.
    secret: bytes = field(repr=False)
    clock: Callable[[], float] = field(default=time.time)

    def issue(self, email: str) -> str:
        claims = {
            'sub': email,
            'scope': ' '.join(OwnerScope),
            'aud': self._AUDIENCE,
            'exp': int(self.clock()) + self.TTL_SECONDS,
        }
        return jwt.encode(claims, self.secret, algorithm=SESSION_ALGORITHM)

    def read(self, token: str) -> frozenset[OwnerScope]:
        try:
            claims = jwt.decode(
                token,
                self.secret,
                algorithms=[SESSION_ALGORITHM],
                audience=self._AUDIENCE,
                options={'require': ['exp', 'sub', 'scope']},
            )
            return frozenset(map(OwnerScope, claims['scope'].split()))
        except (jwt.InvalidTokenError, ValueError) as error:
            raise InvalidSessionError from error
