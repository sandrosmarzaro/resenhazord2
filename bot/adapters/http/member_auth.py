"""What every member route checks before it runs (ADR 0014)."""

from dataclasses import dataclass
from http import HTTPStatus
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request
from fastapi.security import APIKeyCookie

from bot.application.live_roles import LiveRoles, RoleUnavailableError
from bot.application.member_groups import MemberGroups
from bot.domain.models.chat_config import ChatKey, ChatType
from bot.domain.models.member_session import MemberRole, MemberSession
from bot.infrastructure.login_links import LoginLinks
from bot.infrastructure.session_tokens import InvalidSessionError, SessionTokens
from bot.infrastructure.write_limit import Quota, WriteLimit

member_cookie = APIKeyCookie(name='__Host-member', scheme_name='Member', auto_error=False)


@dataclass(frozen=True)
class MemberAuth:
    tokens: SessionTokens
    links: LoginLinks
    writes: WriteLimit
    roles: LiveRoles
    groups: MemberGroups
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


def signed_in(
    auth: Annotated[MemberAuth, Depends(member_auth)],
    cookie: Annotated[str | None, Depends(member_cookie)],
) -> MemberSession:
    try:
        session = auth.tokens.read(cookie or '')
    except InvalidSessionError as error:
        raise HTTPException(HTTPStatus.UNAUTHORIZED) from error
    # A block made after the login ends the session at once.
    if auth.groups.ignores(session):
        raise HTTPException(HTTPStatus.UNAUTHORIZED)
    return session


def member_session(person: Annotated[MemberSession, Depends(signed_in)]) -> MemberSession:
    # Someone who logged in from a private chat still has to choose the group.
    if not person.native_id:
        raise HTTPException(HTTPStatus.CONFLICT)
    return person


def chat_key(session: Annotated[MemberSession, Depends(member_session)]) -> ChatKey:
    # The chat always comes from the session, never from the address.
    return ChatKey(platform=session.platform, native_id=session.native_id, type=ChatType.GROUP)


async def _spend(auth: MemberAuth, session: MemberSession, quota: Quota) -> None:
    if not await auth.writes.admits(session.sub, quota):
        raise HTTPException(
            HTTPStatus.TOO_MANY_REQUESTS, headers={'Retry-After': str(quota.seconds)}
        )


async def suggester(
    auth: Annotated[MemberAuth, Depends(member_auth)],
    session: Annotated[MemberSession, Depends(member_session)],
    _origin: Annotated[None, Depends(from_the_panel)],
) -> None:
    # Any member: a suggestion changes nothing in the chat, so the live role isn't asked.
    await _spend(auth, session, WriteLimit.SUGGESTIONS)


async def group_seeker(
    auth: Annotated[MemberAuth, Depends(member_auth)],
    session: Annotated[MemberSession, Depends(signed_in)],
) -> MemberSession:
    # Each look at the groups asks the platform about every one of them.
    await _spend(auth, session, WriteLimit.GROUPS)
    return session


async def live_writer(
    auth: Annotated[MemberAuth, Depends(member_auth)],
    session: Annotated[MemberSession, Depends(member_session)],
    _origin: Annotated[None, Depends(from_the_panel)],
) -> MemberRole:
    """The role the person has now, so one lost in the chat stops working here at once."""
    await _spend(auth, session, WriteLimit.CHANGES)
    try:
        role = await auth.roles.of(session)
    except RoleUnavailableError as error:
        raise HTTPException(HTTPStatus.SERVICE_UNAVAILABLE) from error
    if role is None or role is MemberRole.MEMBER:
        raise HTTPException(HTTPStatus.FORBIDDEN)
    return role
