"""Who may use the bot's administration: the owner, and devs with fewer scopes (ADR 0019)."""

from collections.abc import Callable
from dataclasses import dataclass
from http import HTTPStatus
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import APIKeyCookie

from bot.adapters.http.auth.member_auth import MemberAuth, member_auth, member_cookie
from bot.adapters.http.auth.owner_auth import OwnerAuth, owner_auth, owner_cookie
from bot.domain.models.people.member_session import MemberSession
from bot.domain.models.people.owner_scope import DEV_SCOPES, OwnerScope
from bot.infrastructure.access.session_tokens import InvalidSessionError, SessionTokens
from bot.infrastructure.mongo.dev_list_store import MongoDevCheck

staff_cookie = APIKeyCookie(name='__Host-staff', scheme_name='Staff', auto_error=False)

Devs = Annotated[MongoDevCheck, Depends()]
StaffCookie = Annotated[str | None, Depends(staff_cookie)]


@dataclass(frozen=True)
class Staff:
    # Who the audit names: the owner, or a dev by the key in the dev list.
    actor: str
    scopes: frozenset[OwnerScope]


def staff_tokens(auth: Annotated[OwnerAuth, Depends(owner_auth)]) -> SessionTokens:
    return SessionTokens(auth.tokens.secret, audience='staff')


Tokens = Annotated[SessionTokens, Depends(staff_tokens)]


async def staff(
    auth: Annotated[OwnerAuth, Depends(owner_auth)],
    tokens: Tokens,
    devs: Devs,
    of_owner: Annotated[str | None, Depends(owner_cookie)],
    of_dev: StaffCookie,
) -> Staff:
    try:
        return Staff('owner', auth.tokens.read(of_owner or ''))
    except InvalidSessionError:
        session = _read(tokens, of_dev)
    # Asked on every request, so a dev taken off the list is out at once.
    if session is None or not await devs.is_dev(session.sub):
        raise HTTPException(HTTPStatus.UNAUTHORIZED)
    return Staff(session.sub, DEV_SCOPES)


def staff_with(scope: OwnerScope) -> Callable[..., None]:
    def check(person: Annotated[Staff, Depends(staff)]) -> None:
        if scope not in person.scopes:
            raise HTTPException(HTTPStatus.FORBIDDEN)

    return check


def logged_in(
    auth: Annotated[MemberAuth, Depends(member_auth)],
    tokens: Tokens,
    of_dev: StaffCookie,
    of_member: Annotated[str | None, Depends(member_cookie)],
) -> MemberSession:
    """Who came through ,login. The latest login counts."""
    sessions = [_read(tokens, of_dev), _read(auth.tokens, of_member)]
    valid = [session for session in sessions if session]
    if not valid:
        raise HTTPException(HTTPStatus.UNAUTHORIZED)
    return max(valid, key=lambda session: session.login_at)


def _read(tokens: SessionTokens, cookie: str | None) -> MemberSession | None:
    try:
        return tokens.read(cookie or '')
    except InvalidSessionError:
        return None
