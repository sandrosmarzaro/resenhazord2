"""Messages from the bot to every group: written, tried, sent and stopped."""

from datetime import UTC, datetime
from http import HTTPStatus
from pathlib import PurePath
from typing import Annotated, Any
from uuid import UUID, uuid7

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.datastructures import UploadFile
from starlette.types import Message

from bot.adapters.http.auth.owner_auth import owner_from_the_panel
from bot.adapters.http.auth.staff_auth import Staff, staff, staff_with
from bot.adapters.http.schemas import AnnouncementBody, NewAnnouncement, ScheduleBody
from bot.application.announcements.announcement_audience import AudienceUnavailableError
from bot.application.announcements.announcements import (
    AnnouncementNotSentError,
    Announcements,
    NobodyToTellError,
)
from bot.application.announcements.announcer import NotShownError
from bot.domain.models.chats.announcement import Announcement, Attachment, StopReason
from bot.domain.models.command.config import Platform
from bot.domain.models.people.dev import Dev
from bot.domain.models.people.owner_scope import OwnerScope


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

# What Discord takes from a bot, the smallest limit of the three.
MAX_ATTACHMENT_BYTES = 10_000_000
MAX_NAME_LENGTH = 100
# The boundaries and headers around the file.
FORM_OVERHEAD_BYTES = 10_000
FILE_FORM = {
    'multipart/form-data': {
        'schema': {
            'type': 'object',
            'required': ['file'],
            'properties': {'file': {'type': 'string', 'format': 'binary'}},
        }
    }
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
            contact.platform, contact.id.removeprefix(f'{contact.platform}:'), announcement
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


@router.put(
    '/{announcement_id}/schedule',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=FROM_THE_PANEL,
    responses=NOT_A_DRAFT | {HTTPStatus.BAD_REQUEST: {'description': 'That moment has passed'}},
)
async def schedule(
    announcement_id: UUID, person: Person, body: ScheduleBody, service: Service
) -> None:
    """Leave a draft to start by itself. The chats are chosen when it starts."""
    if body.at <= datetime.now(UTC):
        raise HTTPException(HTTPStatus.BAD_REQUEST)
    if not await service.schedule(person.actor, announcement_id, body.at):
        raise HTTPException(HTTPStatus.CONFLICT)


@router.delete(
    '/{announcement_id}/schedule',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=FROM_THE_PANEL,
    responses={HTTPStatus.CONFLICT: {'description': 'It is not scheduled'}},
)
async def unschedule(announcement_id: UUID, person: Person, service: Service) -> None:
    if not await service.schedule(person.actor, announcement_id, None):
        raise HTTPException(HTTPStatus.CONFLICT)


@router.put(
    '/{announcement_id}/attachment',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=FROM_THE_PANEL,
    responses=NOT_A_DRAFT
    | {
        HTTPStatus.CONTENT_TOO_LARGE: {'description': 'It is over what every platform takes'},
        HTTPStatus.UNPROCESSABLE_CONTENT: {'description': 'There is no file'},
    },
    openapi_extra={'requestBody': {'required': True, 'content': FILE_FORM}},
)
async def attach(announcement_id: UUID, person: Person, request: Request, service: Service) -> None:
    # An UploadFile parameter would be read whole before anyone asks who is sending it.
    async with _capped(request).form(max_files=1, max_fields=0) as form:
        file = form.get('file')
        if not isinstance(file, UploadFile):
            raise HTTPException(HTTPStatus.UNPROCESSABLE_CONTENT)
        name = PurePath(file.filename or 'arquivo').name[-MAX_NAME_LENGTH:]
        mimetype = file.content_type or 'application/octet-stream'
        attachment = Attachment.of(name, mimetype, await file.read())
    if len(attachment.data) > MAX_ATTACHMENT_BYTES:
        raise HTTPException(HTTPStatus.CONTENT_TOO_LARGE)
    if not await service.store.attach(person.actor, announcement_id, attachment):
        raise HTTPException(HTTPStatus.CONFLICT)


def _capped(request: Request) -> Request:
    """The same request, refused as soon as it brings more than an attachment."""
    left = MAX_ATTACHMENT_BYTES + FORM_OVERHEAD_BYTES

    async def receive() -> Message:
        nonlocal left
        message = await request.receive()
        left -= len(message.get('body', b''))
        if left < 0:
            raise HTTPException(HTTPStatus.CONTENT_TOO_LARGE)
        return message

    return Request(request.scope, receive)


@router.delete(
    '/{announcement_id}/attachment',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=FROM_THE_PANEL,
    responses=NOT_A_DRAFT,
)
async def detach(announcement_id: UUID, person: Person, service: Service) -> None:
    if not await service.store.attach(person.actor, announcement_id, None):
        raise HTTPException(HTTPStatus.CONFLICT)


@router.post(
    '/{announcement_id}/retract',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=FROM_THE_PANEL,
    responses={HTTPStatus.CONFLICT: {'description': 'It has to be sent and not on its way'}},
)
async def retract(announcement_id: UUID, person: Person, service: Service) -> None:
    """Delete it for everyone, wherever the platform still lets."""
    if not await service.retract(person.actor, announcement_id):
        raise HTTPException(HTTPStatus.CONFLICT)
