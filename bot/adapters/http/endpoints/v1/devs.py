"""Who the bot obeys as a dev, in the same list ,dev uses."""

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

from bot.adapters.http.owner_auth import ACTOR, owner_from_the_panel, owner_with
from bot.adapters.http.schemas import PersonBody
from bot.application.dev_roster import DevRoster
from bot.application.people import People
from bot.domain.commands.base import Platform
from bot.domain.exceptions import ExternalServiceError
from bot.domain.models.dev import Dev
from bot.domain.models.owner_scope import OwnerScope

router = APIRouter(prefix='/v1/devs', dependencies=[Depends(owner_with(OwnerScope.DEVS))])

Roster = Annotated[DevRoster, Depends()]


async def person_ids(people: People, platform: Platform, typed: str) -> list[str]:
    try:
        ids = await people.ids_of(platform, typed)
    except ExternalServiceError as error:
        raise HTTPException(HTTPStatus.SERVICE_UNAVAILABLE) from error
    if not ids:
        raise HTTPException(HTTPStatus.NOT_FOUND)
    return ids


@router.get('')
async def list_devs(roster: Roster) -> list[Dev]:
    return await roster.all()


@router.post(
    '',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=[Depends(owner_from_the_panel)],
    responses={
        HTTPStatus.NOT_FOUND: {'description': 'Nobody has this number'},
        HTTPStatus.SERVICE_UNAVAILABLE: {'description': 'WhatsApp did not answer'},
    },
)
async def add_dev(body: PersonBody, request: Request, roster: Roster) -> None:
    ids = await person_ids(request.app.state.people, body.platform, body.id)
    await roster.add(ACTOR, ids)


@router.delete(
    '/{dev_id}',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=[Depends(owner_from_the_panel)],
)
async def remove_dev(dev_id: str, roster: Roster) -> None:
    # Taken from the list, so the address can only name someone who is on it.
    dev = next((one for one in await roster.all() if one.id == dev_id), None)
    if dev is None or not await roster.remove(ACTOR, dev):
        raise HTTPException(HTTPStatus.NOT_FOUND)
