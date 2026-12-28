"""The agent's examples to be: what members suggest and what the owner approves."""

from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from bot.adapters.http.auth.member_auth import chat_key, suggester
from bot.adapters.http.auth.owner_auth import owner_from_the_panel
from bot.adapters.http.auth.staff_auth import staff_with
from bot.adapters.http.schemas.bot import ApprovalBody, SuggestionBody
from bot.application.agent.curation import Curation
from bot.application.chats.chat_settings import UnknownCommandError
from bot.domain.models.agent.curation_item import CurationItem
from bot.domain.models.chats.chat_config import ChatKey
from bot.domain.models.people.owner_scope import OwnerScope
from bot.ports.agent.example_index_port import ExampleIndexError

member_router = APIRouter(prefix='/v1')
router = APIRouter(
    prefix='/v1/curation/items', dependencies=[Depends(staff_with(OwnerScope.CURATION))]
)


def curation(request: Request) -> Curation:
    return request.app.state.curation


Curating = Annotated[Curation, Depends(curation)]


@member_router.get('/commands')
async def list_commands(
    curating: Curating, key: Annotated[ChatKey, Depends(chat_key)]
) -> list[str]:
    return sorted(command.config.name for command in curating.commands.on(key.platform))


@member_router.post(
    '/suggestions', status_code=HTTPStatus.NO_CONTENT, dependencies=[Depends(suggester)]
)
async def suggest(body: SuggestionBody, curating: Curating) -> None:
    try:
        await curating.suggest(body.text, body.command)
    except UnknownCommandError as error:
        raise HTTPException(HTTPStatus.UNPROCESSABLE_ENTITY) from error


@router.get('')
async def list_items(curating: Curating) -> list[CurationItem]:
    return await curating.inbox.pending()


@router.post(
    '/{item_id}/approve',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=[Depends(owner_from_the_panel)],
)
async def approve(item_id: UUID, body: ApprovalBody, curating: Curating) -> None:
    try:
        approved = await curating.approve(item_id, body.command)
    except UnknownCommandError as error:
        raise HTTPException(HTTPStatus.UNPROCESSABLE_ENTITY) from error
    except ExampleIndexError as error:
        raise HTTPException(HTTPStatus.SERVICE_UNAVAILABLE) from error
    if not approved:
        raise HTTPException(HTTPStatus.NOT_FOUND)


@router.delete(
    '/{item_id}',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=[Depends(owner_from_the_panel)],
)
async def reject(item_id: UUID, curating: Curating) -> None:
    if not await curating.verdicts.reject(item_id):
        raise HTTPException(HTTPStatus.NOT_FOUND)
