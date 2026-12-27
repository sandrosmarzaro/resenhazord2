"""The owner's way in, through Cloudflare Access (ADR 0014)."""

from dataclasses import dataclass
from http import HTTPStatus
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request
from fastapi.security import APIKeyCookie

from bot.infrastructure.access.access_identity import AccessIdentity
from bot.infrastructure.access.owner_tokens import OwnerTokens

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


def owner_from_the_panel(
    auth: Annotated[OwnerAuth, Depends(owner_auth)],
    origin: Annotated[str | None, Header()] = None,
) -> None:
    # SameSite lets a sibling subdomain through, so a write also names its origin.
    if origin != auth.origin:
        raise HTTPException(HTTPStatus.FORBIDDEN)
