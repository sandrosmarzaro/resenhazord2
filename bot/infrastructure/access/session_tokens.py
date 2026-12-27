import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import ClassVar

import jwt

from bot.domain.models.people.member_session import MemberSession
from bot.infrastructure.access.signing import SESSION_ALGORITHM


class InvalidSessionError(Exception):
    """Raised for a session token that is forged, expired or incomplete."""


@dataclass(frozen=True)
class SessionTokens:
    """Sessions from ,login as signed JWTs, with nothing stored on the server (ADR 0014)."""

    TTL_SECONDS: ClassVar[int] = 900
    MAX_SECONDS: ClassVar[int] = 3600
    _CLAIMS: ClassVar[tuple[str, ...]] = ('sub', 'chat', 'role', 'login_at')

    # Sentry records local variables by their repr.
    secret: bytes = field(repr=False)
    clock: Callable[[], float] = field(default=time.time)
    # Every kind of session shares the secret, and this keeps one from passing as another.
    audience: str = 'member'

    def issue(self, session: MemberSession) -> str:
        expires = min(int(self.clock()) + self.TTL_SECONDS, session.login_at + self.MAX_SECONDS)
        claims = {**asdict(session), 'aud': self.audience, 'exp': expires}
        return jwt.encode(claims, self.secret, algorithm=SESSION_ALGORITHM)

    def read(self, token: str) -> MemberSession:
        try:
            claims = jwt.decode(
                token,
                self.secret,
                algorithms=[SESSION_ALGORITHM],
                audience=self.audience,
                options={'require': ['exp', *self._CLAIMS]},
            )
            return MemberSession.from_claims(claims)
        except (jwt.InvalidTokenError, ValueError) as error:
            raise InvalidSessionError from error
