import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import ClassVar

import jwt

from bot.domain.models.member_session import MemberRole, MemberSession


class InvalidSessionError(Exception):
    """Raised for a session token that is forged, expired or incomplete."""


@dataclass(frozen=True)
class SessionTokens:
    """Member sessions as signed JWTs, with nothing stored on the server (ADR 0014)."""

    TTL_SECONDS: ClassVar[int] = 900
    MAX_SECONDS: ClassVar[int] = 3600
    # Owner sessions share the secret, so the audience keeps one from passing as the other.
    _AUDIENCE: ClassVar[str] = 'member'
    _ALGORITHM: ClassVar[str] = 'HS256'
    _CLAIMS: ClassVar[tuple[str, ...]] = ('sub', 'chat', 'role', 'login_at')

    secret: bytes
    clock: Callable[[], float] = field(default=time.time)

    def issue(self, session: MemberSession) -> str:
        expires = min(int(self.clock()) + self.TTL_SECONDS, session.login_at + self.MAX_SECONDS)
        claims = {**asdict(session), 'aud': self._AUDIENCE, 'exp': expires}
        return jwt.encode(claims, self.secret, algorithm=self._ALGORITHM)

    def read(self, token: str) -> MemberSession:
        try:
            claims = jwt.decode(
                token,
                self.secret,
                algorithms=[self._ALGORITHM],
                audience=self._AUDIENCE,
                options={'require': ['exp', *self._CLAIMS]},
            )
            fields = {name: claims[name] for name in self._CLAIMS}
            return MemberSession(**{**fields, 'role': MemberRole(claims['role'])})
        except (jwt.InvalidTokenError, ValueError) as error:
            raise InvalidSessionError from error
