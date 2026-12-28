"""The groups the bot is in."""

from datetime import datetime, timedelta
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from bot.adapters.http.auth.owner_auth import owner_from_the_panel
from bot.adapters.http.auth.staff_auth import Staff, staff, staff_with
from bot.adapters.http.schemas.group import ChatImport, ListedChat
from bot.application.chats.chat_directory import ChatDirectory, ChatUnavailableError
from bot.application.chats.chat_refresh import refresh_all
from bot.domain.constants import BR_TIMEZONE
from bot.domain.models.people.owner_scope import OwnerScope
from bot.infrastructure.database.chat_store import SqlChatLookup

USE_PERIOD = timedelta(days=30)


def chat_directory(request: Request) -> ChatDirectory:
    return request.app.state.chats


Person = Annotated[Staff, Depends(staff)]
Store = Annotated[SqlChatLookup, Depends()]
Directory = Annotated[ChatDirectory, Depends(chat_directory)]

router = APIRouter(prefix='/v1/chats', dependencies=[Depends(staff_with(OwnerScope.CHATS))])


@router.get('')
async def list_chats(store: Store) -> list[ListedChat]:
    """The most used in the last 30 days first."""
    since = datetime.now(BR_TIMEZONE).date() - USE_PERIOD
    return [
        ListedChat(
            id=use.chat.id,
            platform=use.chat.platform,
            name=use.chat.name,
            last_seen_on=use.chat.last_seen_on,
            uses=use.uses,
        )
        for use in await store.ranked(since)
    ]


@router.post('/import', dependencies=[Depends(owner_from_the_panel)])
async def import_chats(directory: Directory) -> ChatImport:
    """Ask every platform for its groups now, instead of waiting for the daily import."""
    return ChatImport(failed=await refresh_all(directory))


@router.delete(
    '/{chat_id}',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=[Depends(staff_with(OwnerScope.OPS)), Depends(owner_from_the_panel)],
    responses={
        HTTPStatus.NOT_FOUND: {'description': 'The bot is not in this group'},
        HTTPStatus.SERVICE_UNAVAILABLE: {'description': 'The platform did not let the bot leave'},
    },
)
async def leave_chat(chat_id: UUID, person: Person, store: Store, directory: Directory) -> None:
    """Take the bot out of a group. Only the owner may."""
    chat = await store.find(chat_id)
    if chat is None:
        raise HTTPException(HTTPStatus.NOT_FOUND)
    try:
        await directory.leave(person.actor, chat)
    except ChatUnavailableError as error:
        raise HTTPException(HTTPStatus.SERVICE_UNAVAILABLE) from error
