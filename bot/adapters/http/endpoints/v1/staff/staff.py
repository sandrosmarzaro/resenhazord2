"""A dev's way from ,login into the bot's administration."""

from dataclasses import replace
from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from bot.adapters.http.auth.member_auth import from_the_panel
from bot.adapters.http.auth.staff_auth import Devs, Staff, Tokens, logged_in, staff, staff_cookie
from bot.adapters.http.schemas.staff import StaffEntry, StaffResponse
from bot.domain.models.people.member_session import MemberRole, MemberSession

router = APIRouter(
    prefix='/v1/staff',
    responses={HTTPStatus.UNAUTHORIZED: {'description': 'No valid session'}},
)

Person = Annotated[MemberSession, Depends(logged_in)]


@router.get('/me')
async def me(person: Annotated[Staff, Depends(staff)]) -> StaffResponse:
    return StaffResponse(actor=person.actor, scopes=sorted(person.scopes))


@router.get('/session')
async def may_enter(person: Person, devs: Devs) -> StaffEntry:
    return StaffEntry(allowed=await devs.is_dev(person.sub))


@router.post('/session', status_code=HTTPStatus.NO_CONTENT, dependencies=[Depends(from_the_panel)])
async def enter(response: Response, person: Person, devs: Devs, tokens: Tokens) -> None:
    """Also renews it, up to the same limit after the login as a member's session."""
    if not await devs.is_dev(person.sub):
        raise HTTPException(HTTPStatus.FORBIDDEN)
    session = replace(person, chat=f'{person.platform}:', role=MemberRole.DEV, name='')
    response.set_cookie(
        staff_cookie.model.name,
        tokens.issue(session),
        max_age=tokens.TTL_SECONDS,
        secure=True,
        httponly=True,
        samesite='strict',
    )
