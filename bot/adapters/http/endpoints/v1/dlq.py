"""The commands that failed every attempt, and running one again (ADR 0004)."""

from http import HTTPStatus
from typing import Annotated

from aio_pika.exceptions import AMQPError
from fastapi import APIRouter, Depends, HTTPException, Request

from bot.adapters.http.owner_auth import owner_from_the_panel, owner_with
from bot.adapters.http.schemas import ReplayBody
from bot.domain.models.owner_scope import OwnerScope
from bot.infrastructure.dead_letters import DeadLetter, DeadLetters

router = APIRouter(prefix='/v1/ops/dlq', dependencies=[Depends(owner_with(OwnerScope.OPS))])

# aio_pika raises the socket's own error when the broker is unreachable.
_BROKER_ERRORS = (AMQPError, OSError)


def dead_letters(request: Request) -> DeadLetters:
    # Unset while the bot has no broker, as when it runs without WhatsApp.
    letters = getattr(request.app.state, 'dead_letters', None)
    if letters is None:
        raise HTTPException(HTTPStatus.NOT_FOUND)
    return letters


Letters = Annotated[DeadLetters, Depends(dead_letters)]


@router.get('')
async def list_dead_letters(letters: Letters) -> list[DeadLetter]:
    try:
        return await letters.preview()
    except _BROKER_ERRORS as error:
        raise HTTPException(HTTPStatus.SERVICE_UNAVAILABLE) from error


@router.post(
    '/replay',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=[Depends(owner_from_the_panel)],
)
async def replay(body: ReplayBody, letters: Letters) -> None:
    try:
        replayed = await letters.replay(body.id)
    except _BROKER_ERRORS as error:
        raise HTTPException(HTTPStatus.SERVICE_UNAVAILABLE) from error
    if not replayed:
        raise HTTPException(HTTPStatus.NOT_FOUND)
