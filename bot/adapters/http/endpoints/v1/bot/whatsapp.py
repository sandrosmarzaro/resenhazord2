"""Whether WhatsApp is paired, and pairing it again (PRD 7.1)."""

from http import HTTPStatus
from typing import Annotated

from aio_pika.exceptions import AMQPError
from fastapi import APIRouter, Depends, HTTPException, Request

from bot.adapters.http.auth.owner_auth import owner_from_the_panel
from bot.adapters.http.auth.staff_auth import staff_with
from bot.domain.models.chats.link_state import LinkState
from bot.domain.models.people.owner_scope import OwnerScope
from bot.infrastructure.platform.whatsapp_link import WhatsAppLink

router = APIRouter(prefix='/v1/ops/whatsapp', dependencies=[Depends(staff_with(OwnerScope.OPS))])


def whatsapp_link(request: Request) -> WhatsAppLink:
    # Unset without the broker or Redis, and then there is no gateway to ask.
    link = getattr(request.app.state, 'whatsapp_link', None)
    if link is None:
        raise HTTPException(HTTPStatus.NOT_FOUND)
    return link


Link = Annotated[WhatsAppLink, Depends(whatsapp_link)]


@router.get('')
async def read_link(link: Link) -> LinkState:
    return await link.read()


@router.post(
    '/repair',
    status_code=HTTPStatus.ACCEPTED,
    dependencies=[Depends(owner_from_the_panel)],
)
async def repair(link: Link) -> None:
    try:
        asked = await link.repair()
    except (AMQPError, OSError) as error:
        raise HTTPException(HTTPStatus.SERVICE_UNAVAILABLE) from error
    if not asked:
        raise HTTPException(HTTPStatus.CONFLICT)
