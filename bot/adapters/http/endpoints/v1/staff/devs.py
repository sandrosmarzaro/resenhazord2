"""Who the bot obeys as a dev, in the same list ,dev uses."""

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

from bot.adapters.http.auth.owner_auth import owner_from_the_panel
from bot.adapters.http.auth.staff_auth import Staff, staff, staff_with
from bot.adapters.http.schemas.staff import PersonBody
from bot.application.chats.dev_roster import DevRoster
from bot.application.chats.people import People
from bot.domain.exceptions import ExternalServiceError
from bot.domain.models.command.config import Platform
from bot.domain.models.people.dev import Dev
from bot.domain.models.people.owner_scope import OwnerScope
from bot.infrastructure.database.audit_store import SqlAuditStore
from bot.infrastructure.mongo.dev_list_store import MongoDevList

Person = Annotated[Staff, Depends(staff)]

router = APIRouter(prefix='/v1/devs', dependencies=[Depends(staff_with(OwnerScope.DEVS))])


def dev_roster() -> DevRoster:
    return DevRoster(MongoDevList(), SqlAuditStore.around)


Roster = Annotated[DevRoster, Depends(dev_roster)]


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
async def add_dev(person: Person, body: PersonBody, request: Request, roster: Roster) -> None:
    ids = await person_ids(request.app.state.people, body.platform, body.id)
    await roster.add(person.actor, ids)


@router.delete(
    '/{dev_id}',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=[Depends(owner_from_the_panel)],
)
async def remove_dev(person: Person, dev_id: str, roster: Roster) -> None:
    # Taken from the list, so the address can only name someone who is on it.
    dev = next((one for one in await roster.all() if one.id == dev_id), None)
    if dev is None or not await roster.remove(person.actor, dev):
        raise HTTPException(HTTPStatus.NOT_FOUND)
