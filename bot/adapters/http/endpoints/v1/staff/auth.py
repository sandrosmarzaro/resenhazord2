"""The member's session in the web panel."""

from dataclasses import replace
from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import APIKeyCookie

from bot.adapters.http.auth.member_auth import (
    MemberAuth,
    from_the_panel,
    group_seeker,
    member_auth,
    member_cookie,
    member_session,
    within_the_limit,
)
from bot.adapters.http.auth.staff_auth import staff_cookie
from bot.adapters.http.schemas.staff import ChatChoice, LoginToken, MeResponse
from bot.application.chats.live_roles import RoleUnavailableError
from bot.application.chats.member_groups import MemberGroup
from bot.domain.models.people.member_session import MemberSession

router = APIRouter(prefix='/v1')


@router.post(
    '/auth/exchange',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=[Depends(from_the_panel), Depends(within_the_limit)],
)
async def exchange(
    body: LoginToken,
    request: Request,
    response: Response,
    auth: Annotated[MemberAuth, Depends(member_auth)],
) -> None:
    session = await auth.links.redeem(body.token)
    if session is None:
        raise HTTPException(HTTPStatus.UNAUTHORIZED)
    _start(response, auth, await request.app.state.group_names.named(session))


@router.post(
    '/auth/renew', status_code=HTTPStatus.NO_CONTENT, dependencies=[Depends(from_the_panel)]
)
async def renew(
    response: Response,
    auth: Annotated[MemberAuth, Depends(member_auth)],
    session: Annotated[MemberSession, Depends(member_session)],
) -> None:
    try:
        role = await auth.roles.of(session)
    except RoleUnavailableError as error:
        # The current cookie still works until it expires, so the panel can try again.
        raise HTTPException(HTTPStatus.SERVICE_UNAVAILABLE) from error
    if role is None:
        response.status_code = HTTPStatus.UNAUTHORIZED
        _end(response, member_cookie)
        return
    _start(response, auth, replace(session, role=role))


@router.get('/groups')
async def groups(
    auth: Annotated[MemberAuth, Depends(member_auth)],
    person: Annotated[MemberSession, Depends(group_seeker)],
) -> list[MemberGroup]:
    return await auth.groups.of(person)


@router.post(
    '/auth/group', status_code=HTTPStatus.NO_CONTENT, dependencies=[Depends(from_the_panel)]
)
async def choose_group(
    body: ChatChoice,
    response: Response,
    auth: Annotated[MemberAuth, Depends(member_auth)],
    person: Annotated[MemberSession, Depends(group_seeker)],
) -> None:
    try:
        session = await auth.groups.enter(person, body.chat)
    except RoleUnavailableError as error:
        raise HTTPException(HTTPStatus.SERVICE_UNAVAILABLE) from error
    if session is None:
        raise HTTPException(HTTPStatus.NOT_FOUND)
    _start(response, auth, session)


@router.post(
    '/auth/logout', status_code=HTTPStatus.NO_CONTENT, dependencies=[Depends(from_the_panel)]
)
async def logout(response: Response) -> None:
    _end(response, member_cookie)
    # A dev entered the administration from here.
    _end(response, staff_cookie)


@router.get('/me')
async def me(session: Annotated[MemberSession, Depends(member_session)]) -> MeResponse:
    return MeResponse(chat=session.chat, name=session.name, role=session.role)


def _start(response: Response, auth: MemberAuth, session: MemberSession) -> None:
    response.set_cookie(
        member_cookie.model.name,
        auth.tokens.issue(session),
        max_age=auth.tokens.TTL_SECONDS,
        secure=True,
        httponly=True,
        samesite='strict',
    )


def _end(response: Response, cookie: APIKeyCookie) -> None:
    response.delete_cookie(cookie.model.name, secure=True, httponly=True, samesite='strict')
