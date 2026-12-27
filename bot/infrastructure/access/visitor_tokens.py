import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import ClassVar

import jwt

from bot.infrastructure.access.signing import SESSION_ALGORITHM


@dataclass(frozen=True)
class VisitorTokens:
    """Says that Turnstile let this browser in, for an hour. It names nobody."""

    TTL_SECONDS: ClassVar[int] = 3600
    # The other sessions share the secret, so the audience keeps one from passing as another.
    _AUDIENCE: ClassVar[str] = 'visitor'

    # Sentry records local variables by their repr.
    secret: bytes = field(repr=False)
    clock: Callable[[], float] = field(default=time.time)

    def issue(self) -> str:
        claims = {'aud': self._AUDIENCE, 'exp': int(self.clock()) + self.TTL_SECONDS}
        return jwt.encode(claims, self.secret, algorithm=SESSION_ALGORITHM)

    def admits(self, token: str) -> bool:
        try:
            jwt.decode(
                token,
                self.secret,
                algorithms=[SESSION_ALGORITHM],
                audience=self._AUDIENCE,
                options={'require': ['exp']},
            )
        except jwt.InvalidTokenError:
            return False
        return True
