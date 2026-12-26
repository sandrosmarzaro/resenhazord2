"""The member's session in the web panel."""

from dataclasses import replace
from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from bot.adapters.http.member_auth import (
    MemberAuth,
    from_the_panel,
    member_auth,
    member_cookie,
    member_session,
    within_the_limit,
)
from bot.adapters.http.schemas import LoginToken, MeResponse
from bot.application.live_roles import RoleUnavailableError
from bot.domain.models.member_session import MemberSession

router = APIRouter(prefix='/v1')


@router.post(
    '/auth/exchange',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=[Depends(from_the_panel), Depends(within_the_limit)],
)
async def exchange(
    body: LoginToken, response: Response, auth: Annotated[MemberAuth, Depends(member_auth)]
) -> None:
    session = await auth.links.redeem(body.token)
    if session is None:
        raise HTTPException(HTTPStatus.UNAUTHORIZED)
    _start(response, auth, session)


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
        _end(response)
        return
    _start(response, auth, replace(session, role=role))


@router.post(
    '/auth/logout', status_code=HTTPStatus.NO_CONTENT, dependencies=[Depends(from_the_panel)]
)
async def logout(response: Response) -> None:
    _end(response)


@router.get('/me')
async def me(session: Annotated[MemberSession, Depends(member_session)]) -> MeResponse:
    return MeResponse(chat=session.chat, role=session.role)


def _start(response: Response, auth: MemberAuth, session: MemberSession) -> None:
    response.set_cookie(
        member_cookie.model.name,
        auth.tokens.issue(session),
        max_age=auth.tokens.TTL_SECONDS,
        secure=True,
        httponly=True,
        samesite='strict',
    )


def _end(response: Response) -> None:
    response.delete_cookie(member_cookie.model.name, secure=True, httponly=True, samesite='strict')
