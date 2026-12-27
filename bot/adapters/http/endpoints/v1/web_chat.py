"""The chat on the home, for people with no account."""

from base64 import b64encode
from http import HTTPStatus
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response

from bot.adapters.http.auth.visitor_address import visitor_country
from bot.adapters.http.auth.web_chat_access import (
    Access,
    Address,
    admitted,
    from_the_home,
    visitor_cookie,
    within_the_checks,
)
from bot.adapters.http.schemas.web_chat import (
    ChatPart,
    VisitorCheck,
    WebChatAnswer,
    WebChatInfo,
    WebChatMessage,
)
from bot.application.commands.web_chat import WebChatBusyError
from bot.domain.models.usage.moment import Origin, VisitOutcome

router = APIRouter(prefix='/v1/public/chat')


@router.get('')
async def read_chat(access: Access) -> WebChatInfo:
    return WebChatInfo(site_key=access.turnstile.site_key)


@router.post(
    '/session',
    status_code=HTTPStatus.NO_CONTENT,
    dependencies=[Depends(from_the_home), Depends(within_the_checks)],
)
async def start(body: VisitorCheck, response: Response, access: Access, address: Address) -> None:
    try:
        passed = await access.turnstile.passed(body.token, address)
    except httpx.HTTPError as error:
        raise HTTPException(HTTPStatus.SERVICE_UNAVAILABLE) from error
    if not passed:
        raise HTTPException(HTTPStatus.UNAUTHORIZED)
    response.set_cookie(
        visitor_cookie.model.name,
        access.tokens.issue(),
        max_age=access.tokens.TTL_SECONDS,
        secure=True,
        httponly=True,
        samesite='strict',
    )


@router.post('/messages', dependencies=[Depends(from_the_home), Depends(admitted)])
async def send(
    body: WebChatMessage,
    access: Access,
    address: Address,
    country: Annotated[str, Depends(visitor_country)],
) -> WebChatAnswer:
    try:
        answer = await access.chat.answer(body.text, Origin(country, body.timezone))
    except WebChatBusyError as error:
        raise HTTPException(HTTPStatus.SERVICE_UNAVAILABLE) from error
    access.visits.record(address, answer.command, VisitOutcome(answer.kind))
    parts = [
        ChatPart(text=part.text, image=_encoded(part.image), audio=_encoded(part.audio))
        for part in answer.parts
    ]
    return WebChatAnswer(kind=answer.kind, parts=parts)


def _encoded(media: bytes | None) -> str | None:
    return b64encode(media).decode() if media else None
