"""What the chat on the home checks before it runs a command (ADR 0020)."""

from dataclasses import dataclass
from http import HTTPStatus
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request
from fastapi.security import APIKeyCookie
from redis.exceptions import RedisError

from bot.adapters.http.auth.visitor_address import visitor_address
from bot.application.commands.web_chat import WebChat
from bot.application.usage.visit_log import VisitLog
from bot.domain.models.usage.moment import VisitOutcome
from bot.infrastructure.access.turnstile import Turnstile
from bot.infrastructure.access.visitor_limit import VisitorLimit
from bot.infrastructure.access.visitor_tokens import VisitorTokens

visitor_cookie = APIKeyCookie(name='__Host-visitor', scheme_name='Visitor', auto_error=False)


@dataclass(frozen=True)
class WebChatAccess:
    chat: WebChat
    turnstile: Turnstile
    tokens: VisitorTokens
    limit: VisitorLimit
    visits: VisitLog
    origin: str


def web_chat_access(request: Request) -> WebChatAccess:
    # Unset until its settings are, and closed by its flag.
    access = getattr(request.app.state, 'web_chat', None)
    if access is None or not access.chat.is_open:
        raise HTTPException(HTTPStatus.NOT_FOUND)
    return access


Access = Annotated[WebChatAccess, Depends(web_chat_access)]
Address = Annotated[str, Depends(visitor_address)]


def from_the_home(access: Access, origin: Annotated[str | None, Header()] = None) -> None:
    if origin != access.origin:
        raise HTTPException(HTTPStatus.FORBIDDEN)


async def within_the_checks(access: Access, address: Address) -> None:
    try:
        admitted = await access.limit.admits_check(address)
    except RedisError as error:
        raise HTTPException(HTTPStatus.SERVICE_UNAVAILABLE) from error
    if not admitted:
        raise _too_many(access.limit.CHECKS.seconds)


async def admitted(
    access: Access, address: Address, cookie: Annotated[str | None, Depends(visitor_cookie)]
) -> None:
    if not access.tokens.admits(cookie or ''):
        raise HTTPException(HTTPStatus.UNAUTHORIZED)
    # Without the counts anyone could ask forever, so the chat closes.
    try:
        quota = await access.limit.refuses(address)
    except RedisError as error:
        raise HTTPException(HTTPStatus.SERVICE_UNAVAILABLE) from error
    if quota:
        access.visits.record(address, '', VisitOutcome.REFUSED)
        raise _too_many(quota.seconds)


def _too_many(seconds: int) -> HTTPException:
    return HTTPException(HTTPStatus.TOO_MANY_REQUESTS, headers={'Retry-After': str(seconds)})
