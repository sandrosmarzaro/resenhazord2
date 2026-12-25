"""The member's session in the web panel."""

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from bot.adapters.http.member_auth import (
    MemberAuth,
    from_the_panel,
    member_auth,
    member_cookie,
    member_session,
)
from bot.adapters.http.schemas import LoginToken, MeResponse
from bot.domain.models.member_session import MemberSession

router = APIRouter(prefix='/v1')


@router.post(
    '/auth/exchange', status_code=HTTPStatus.NO_CONTENT, dependencies=[Depends(from_the_panel)]
)
async def exchange(
    body: LoginToken, response: Response, auth: Annotated[MemberAuth, Depends(member_auth)]
) -> None:
    session = await auth.links.redeem(body.token)
    if session is None:
        raise HTTPException(HTTPStatus.UNAUTHORIZED)
    response.set_cookie(
        member_cookie.model.name,
        auth.tokens.issue(session),
        max_age=auth.tokens.TTL_SECONDS,
        secure=True,
        httponly=True,
        samesite='strict',
    )


@router.post(
    '/auth/logout', status_code=HTTPStatus.NO_CONTENT, dependencies=[Depends(from_the_panel)]
)
async def logout(response: Response) -> None:
    response.delete_cookie(member_cookie.model.name, secure=True, httponly=True, samesite='strict')


@router.get('/me')
async def me(session: Annotated[MemberSession, Depends(member_session)]) -> MeResponse:
    return MeResponse(chat=session.chat, role=session.role)
