"""What every member route checks before it runs (ADR 0014)."""

from dataclasses import dataclass
from http import HTTPStatus
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request
from fastapi.security import APIKeyCookie

from bot.application.live_roles import LiveRoles
from bot.domain.models.member_session import MemberSession
from bot.infrastructure.login_links import LoginLinks
from bot.infrastructure.session_tokens import InvalidSessionError, SessionTokens

member_cookie = APIKeyCookie(name='__Host-member', auto_error=False)


@dataclass(frozen=True)
class MemberAuth:
    tokens: SessionTokens
    links: LoginLinks
    roles: LiveRoles
    origin: str


def member_auth(request: Request) -> MemberAuth:
    # Unset until JWT_SECRET, WEB_ORIGIN and REDIS_URL are, and then the panel has no API.
    auth = getattr(request.app.state, 'member_auth', None)
    if auth is None:
        raise HTTPException(HTTPStatus.NOT_FOUND)
    return auth


def from_the_panel(
    auth: Annotated[MemberAuth, Depends(member_auth)],
    origin: Annotated[str | None, Header()] = None,
) -> None:
    # SameSite lets a sibling subdomain through, so a write also names its origin.
    if origin != auth.origin:
        raise HTTPException(HTTPStatus.FORBIDDEN)


def member_session(
    auth: Annotated[MemberAuth, Depends(member_auth)],
    cookie: Annotated[str | None, Depends(member_cookie)],
) -> MemberSession:
    try:
        return auth.tokens.read(cookie or '')
    except InvalidSessionError as error:
        raise HTTPException(HTTPStatus.UNAUTHORIZED) from error
