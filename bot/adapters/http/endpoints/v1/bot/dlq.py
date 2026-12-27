"""The commands that failed every attempt, to run again or delete (ADR 0004)."""

from dataclasses import replace
from http import HTTPStatus
from typing import Annotated

from aio_pika.exceptions import AMQPError
from fastapi import APIRouter, Depends, HTTPException, Request

from bot.adapters.http.auth.owner_auth import owner_from_the_panel
from bot.adapters.http.auth.staff_auth import staff_with
from bot.adapters.http.schemas.bot import DeadLetterActions
from bot.application.chats.group_names import GroupNames
from bot.domain.models.command.config import Platform
from bot.domain.models.people.owner_scope import OwnerScope
from bot.infrastructure.broker.dead_letters import DeadLetter, DeadLetters

router = APIRouter(prefix='/v1/ops/dlq', dependencies=[Depends(staff_with(OwnerScope.OPS))])

# aio_pika raises the socket's own error when the broker is unreachable.
_BROKER_ERRORS = (AMQPError, OSError)


def dead_letters(request: Request) -> DeadLetters:
    # Unset while the bot has no broker, as when it runs without WhatsApp.
    letters = getattr(request.app.state, 'dead_letters', None)
    if letters is None:
        raise HTTPException(HTTPStatus.NOT_FOUND)
    return letters


Letters = Annotated[DeadLetters, Depends(dead_letters)]


def group_names(request: Request) -> GroupNames:
    return request.app.state.group_names


@router.get('')
async def list_dead_letters(
    letters: Letters, names: Annotated[GroupNames, Depends(group_names)]
) -> list[DeadLetter]:
    try:
        listed = await letters.preview()
    except _BROKER_ERRORS as error:
        raise HTTPException(HTTPStatus.SERVICE_UNAVAILABLE) from error
    named = await names.of(Platform.WHATSAPP, {letter.chat for letter in listed})
    return [replace(letter, chat_name=named.get(letter.chat)) for letter in listed]


@router.post(
    '/actions',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=[Depends(owner_from_the_panel)],
)
async def settle(body: DeadLetterActions, letters: Letters) -> None:
    try:
        settled = await letters.settle(body.actions)
    except _BROKER_ERRORS as error:
        raise HTTPException(HTTPStatus.SERVICE_UNAVAILABLE) from error
    if not settled:
        raise HTTPException(HTTPStatus.NOT_FOUND)
