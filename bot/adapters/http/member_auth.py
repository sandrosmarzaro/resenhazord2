"""What every member route checks before it runs (ADR 0014)."""

from dataclasses import dataclass
from http import HTTPStatus
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request
from fastapi.security import APIKeyCookie

from bot.application.live_roles import LiveRoles, RoleUnavailableError
from bot.domain.models.member_session import MemberRole, MemberSession
from bot.infrastructure.login_links import LoginLinks
from bot.infrastructure.session_tokens import InvalidSessionError, SessionTokens
from bot.infrastructure.write_limit import WriteLimit

member_cookie = APIKeyCookie(name='__Host-member', scheme_name='Member', auto_error=False)


@dataclass(frozen=True)
class MemberAuth:
    tokens: SessionTokens
    links: LoginLinks
    writes: WriteLimit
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


async def within_the_limit(
    request: Request,
    auth: Annotated[MemberAuth, Depends(member_auth)],
    cf_connecting_ip: Annotated[str | None, Header(include_in_schema=False)] = None,
) -> None:
    # Behind the tunnel every connection comes from cloudflared, and Cloudflare names the
    # visitor. It overwrites the header, so a visitor can't pick another address.
    connection = request.client.host if request.client else ''
    if not await auth.links.admits(cf_connecting_ip or connection):
        raise HTTPException(
            HTTPStatus.TOO_MANY_REQUESTS, headers={'Retry-After': str(auth.links.TRY_SECONDS)}
        )


def member_session(
    auth: Annotated[MemberAuth, Depends(member_auth)],
    cookie: Annotated[str | None, Depends(member_cookie)],
) -> MemberSession:
    try:
        return auth.tokens.read(cookie or '')
    except InvalidSessionError as error:
        raise HTTPException(HTTPStatus.UNAUTHORIZED) from error


async def live_writer(
    auth: Annotated[MemberAuth, Depends(member_auth)],
    session: Annotated[MemberSession, Depends(member_session)],
    _origin: Annotated[None, Depends(from_the_panel)],
) -> MemberRole:
    """The role the person has now, so one lost in the chat stops working here at once."""
    if not await auth.writes.admits(session.sub):
        raise HTTPException(
            HTTPStatus.TOO_MANY_REQUESTS, headers={'Retry-After': str(auth.writes.SECONDS)}
        )
    try:
        role = await auth.roles.of(session)
    except RoleUnavailableError as error:
        raise HTTPException(HTTPStatus.SERVICE_UNAVAILABLE) from error
    if role is None or role is MemberRole.MEMBER:
        raise HTTPException(HTTPStatus.FORBIDDEN)
    return role
