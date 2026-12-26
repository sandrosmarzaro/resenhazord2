import asyncio
from collections.abc import Callable
from typing import Any, ClassVar, Self

import jwt


class InvalidAssertionError(Exception):
    """Raised for an assertion that Cloudflare Access did not sign for this application."""


class AccessUnavailableError(Exception):
    """Raised when Cloudflare's signing keys can't be fetched."""


class AccessIdentity:
    """Who Cloudflare Access let through, from the JWT it adds to the request (ADR 0014)."""

    _ALGORITHM: ClassVar[str] = 'RS256'
    _KEYS_TIMEOUT_SECONDS: ClassVar[int] = 5

    def __init__(self, team_domain: str, audience: str, signing_key: Callable[[str], Any]) -> None:
        self._issuer = f'https://{team_domain}'
        self._audience = audience
        self._signing_key = signing_key

    @classmethod
    def of_team(cls, team_domain: str, audience: str) -> Self:
        # The client caches the keys and fetches them again when Cloudflare rotates them.
        keys = jwt.PyJWKClient(
            f'https://{team_domain}/cdn-cgi/access/certs', timeout=cls._KEYS_TIMEOUT_SECONDS
        )
        return cls(team_domain, audience, keys.get_signing_key_from_jwt)

    async def email(self, assertion: str) -> str:
        try:
            # The client fetches with urllib, which would block the event loop.
            key = await asyncio.to_thread(self._signing_key, assertion)
            claims = jwt.decode(
                assertion,
                key,
                algorithms=[self._ALGORITHM],
                audience=self._audience,
                issuer=self._issuer,
                options={'require': ['exp', 'email']},
            )
        except jwt.PyJWKClientConnectionError as error:
            raise AccessUnavailableError from error
        except (jwt.InvalidTokenError, jwt.PyJWKClientError) as error:
            raise InvalidAssertionError from error
        return claims['email']
