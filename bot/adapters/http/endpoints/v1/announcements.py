"""Messages from the bot to every group: written, tried, sent and stopped."""

from http import HTTPStatus
from typing import Annotated, Any
from uuid import UUID, uuid7

from fastapi import APIRouter, Depends, HTTPException, Request

from bot.adapters.http.owner_auth import owner_from_the_panel
from bot.adapters.http.schemas import AnnouncementBody, NewAnnouncement
from bot.adapters.http.staff_auth import Staff, staff, staff_with
from bot.application.announcement_audience import AudienceUnavailableError
from bot.application.announcements import (
    AnnouncementNotSentError,
    Announcements,
    NobodyToTellError,
)
from bot.application.announcer import NotShownError
from bot.domain.commands.base import Platform
from bot.domain.models.announcement import Announcement, StopReason
from bot.domain.models.dev import Dev
from bot.domain.models.owner_scope import OwnerScope


def announcement_service(request: Request) -> Announcements:
    return request.app.state.announcements


def own_contact(request: Request, person: Annotated[Staff, Depends(staff)]) -> Dev | None:
    """Where the person at the panel gets a test. The owner's is in the settings."""
    key = request.app.state.owner_contact if person.actor == 'owner' else person.actor
    return Dev.of(key) if key else None


Person = Annotated[Staff, Depends(staff)]
Service = Annotated[Announcements, Depends(announcement_service)]
FROM_THE_PANEL = [Depends(owner_from_the_panel)]
NOT_A_DRAFT: dict[int | str, dict[str, Any]] = {
    HTTPStatus.CONFLICT: {'description': 'It is gone or was already sent'}
}

router = APIRouter(
    prefix='/v1/announcements', dependencies=[Depends(staff_with(OwnerScope.ANNOUNCEMENTS))]
)


@router.get('')
async def list_announcements(service: Service) -> list[Announcement]:
    """The newest first."""
    return await service.store.latest()


@router.get('/reach')
async def read_reach(service: Service) -> dict[Platform, int | None]:
    """How many chats each connected platform reaches. None when it can't say."""
    return await service.audience.reach()


@router.post('', status_code=HTTPStatus.CREATED, dependencies=FROM_THE_PANEL)
async def create(person: Person, body: AnnouncementBody, service: Service) -> NewAnnouncement:
    draft = Announcement(uuid7(), body.text, tuple(body.platforms))
    await service.store.write(person.actor, draft)
    return NewAnnouncement(id=draft.id)


@router.put(
    '/{announcement_id}',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=FROM_THE_PANEL,
    responses=NOT_A_DRAFT,
)
async def edit(
    announcement_id: UUID, person: Person, body: AnnouncementBody, service: Service
) -> None:
    draft = Announcement(announcement_id, body.text, tuple(body.platforms))
    # Otherwise an edit would bring back one that was deleted.
    known = await service.store.find(announcement_id)
    if known is None or not await service.store.write(person.actor, draft):
        raise HTTPException(HTTPStatus.CONFLICT)


@router.delete(
    '/{announcement_id}',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=FROM_THE_PANEL,
    responses=NOT_A_DRAFT,
)
async def delete(announcement_id: UUID, person: Person, service: Service) -> None:
    if not await service.store.delete(person.actor, announcement_id):
        raise HTTPException(HTTPStatus.CONFLICT)


@router.post(
    '/{announcement_id}/test',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=FROM_THE_PANEL,
    responses={
        HTTPStatus.NOT_FOUND: {'description': 'There is no such announcement'},
        HTTPStatus.CONFLICT: {'description': 'Nobody told the bot how to reach this person'},
        HTTPStatus.SERVICE_UNAVAILABLE: {'description': 'The platform did not take it'},
    },
)
async def send_test(
    announcement_id: UUID, service: Service, contact: Annotated[Dev | None, Depends(own_contact)]
) -> None:
    """Send it only to who asks."""
    announcement = await service.store.find(announcement_id)
    if announcement is None:
        raise HTTPException(HTTPStatus.NOT_FOUND)
    if contact is None:
        raise HTTPException(HTTPStatus.CONFLICT)
    try:
        await service.announcer.send_test(
            contact.platform, contact.id.removeprefix(f'{contact.platform}:'), announcement.text
        )
    except NotShownError as error:
        raise HTTPException(HTTPStatus.SERVICE_UNAVAILABLE) from error


@router.post(
    '/{announcement_id}/send',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=FROM_THE_PANEL,
    responses={
        HTTPStatus.CONFLICT: {'description': 'It is gone, changed or already on its way'},
        HTTPStatus.UNPROCESSABLE_CONTENT: {'description': 'No chat takes announcements'},
        HTTPStatus.SERVICE_UNAVAILABLE: {'description': 'A platform could not say its chats'},
    },
)
async def send(announcement_id: UUID, person: Person, service: Service) -> None:
    """Start a draft, or go on with one that was stopped."""
    try:
        await service.send(person.actor, announcement_id)
    except AnnouncementNotSentError as error:
        raise HTTPException(HTTPStatus.CONFLICT) from error
    except NobodyToTellError as error:
        raise HTTPException(HTTPStatus.UNPROCESSABLE_CONTENT) from error
    except AudienceUnavailableError as error:
        raise HTTPException(HTTPStatus.SERVICE_UNAVAILABLE) from error


@router.post(
    '/{announcement_id}/stop',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=FROM_THE_PANEL,
    responses={HTTPStatus.CONFLICT: {'description': 'It is not being sent'}},
)
async def stop(announcement_id: UUID, person: Person, service: Service) -> None:
    if not await service.store.stop(person.actor, announcement_id, StopReason.PERSON):
        raise HTTPException(HTTPStatus.CONFLICT)
