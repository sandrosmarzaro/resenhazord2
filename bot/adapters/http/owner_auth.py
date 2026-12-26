"""What every owner route checks before it runs (ADR 0014)."""

from collections.abc import Callable
from dataclasses import dataclass
from http import HTTPStatus
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request
from fastapi.security import APIKeyCookie

from bot.domain.models.owner_scope import OwnerScope
from bot.infrastructure.access_identity import AccessIdentity
from bot.infrastructure.owner_tokens import OwnerTokens
from bot.infrastructure.session_tokens import InvalidSessionError

# Only the owner writes until devs have a session of their own.
ACTOR = 'owner'

owner_cookie = APIKeyCookie(name='__Host-owner', scheme_name='Owner', auto_error=False)


@dataclass(frozen=True)
class OwnerAuth:
    identity: AccessIdentity
    tokens: OwnerTokens
    emails: frozenset[str]
    origin: str


def owner_auth(request: Request) -> OwnerAuth:
    # Unset until the Access settings are, and then the owner routes don't exist.
    auth = getattr(request.app.state, 'owner_auth', None)
    if auth is None:
        raise HTTPException(HTTPStatus.NOT_FOUND)
    return auth


def owner_with(scope: OwnerScope) -> Callable[..., None]:
    def check(
        auth: Annotated[OwnerAuth, Depends(owner_auth)],
        cookie: Annotated[str | None, Depends(owner_cookie)],
    ) -> None:
        try:
            scopes = auth.tokens.read(cookie or '')
        except InvalidSessionError as error:
            raise HTTPException(HTTPStatus.UNAUTHORIZED) from error
        if scope not in scopes:
            raise HTTPException(HTTPStatus.FORBIDDEN)

    return check


def owner_from_the_panel(
    auth: Annotated[OwnerAuth, Depends(owner_auth)],
    origin: Annotated[str | None, Header()] = None,
) -> None:
    # SameSite lets a sibling subdomain through, so a write also names its origin.
    if origin != auth.origin:
        raise HTTPException(HTTPStatus.FORBIDDEN)
