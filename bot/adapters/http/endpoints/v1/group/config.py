"""One chat's configuration, as ,config shows and changes it."""

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

from bot.adapters.http.auth.member_auth import chat_key, live_writer, member_session
from bot.adapters.http.schemas.group import ConfigResponse, MemberBody, PolicyBody, SwitchBody
from bot.application.chats.chat_settings import ChatSettings, UnknownCommandError
from bot.domain.models.chats.chat_config import ChatKey, DevAccess
from bot.domain.models.people.member_session import MemberRole, MemberSession

router = APIRouter(prefix='/v1/config')


def chat_settings(request: Request) -> ChatSettings:
    return request.app.state.chat_settings


Settings = Annotated[ChatSettings, Depends(chat_settings)]
Key = Annotated[ChatKey, Depends(chat_key)]
Writer = Annotated[MemberRole, Depends(live_writer)]


@router.get('')
async def read_config(
    settings: Settings, key: Key, session: Annotated[MemberSession, Depends(member_session)]
) -> ConfigResponse:
    config, commands = await settings.read(key)
    # In the chat only an admin lists who is blocked, by phone number.
    manages = session.role is not MemberRole.MEMBER
    return ConfigResponse(
        policy=config.policy,
        dev_admin=config.dev_admin,
        commands=commands,
        blocked=[member.key for member in config.blocked] if manages else [],
    )


@router.put('/overrides/{command}', status_code=HTTPStatus.NO_CONTENT)
async def set_override(
    command: str, body: SwitchBody, settings: Settings, key: Key, _role: Writer
) -> None:
    await _toggle(settings, key, command, enabled=body.enabled)


@router.delete('/overrides/{command}', status_code=HTTPStatus.NO_CONTENT)
async def clear_override(command: str, settings: Settings, key: Key, _role: Writer) -> None:
    await _toggle(settings, key, command, enabled=None)


@router.put('/policy', status_code=HTTPStatus.NO_CONTENT)
async def set_policy(body: PolicyBody, settings: Settings, key: Key, _role: Writer) -> None:
    await settings.store.apply(key, body.policy)


@router.put('/dev-admin', status_code=HTTPStatus.NO_CONTENT)
async def set_dev_admin(body: SwitchBody, settings: Settings, key: Key, role: Writer) -> None:
    # As in the chat: a dev could otherwise grant it to themselves.
    if body.enabled and role is not MemberRole.ADMIN:
        raise HTTPException(HTTPStatus.FORBIDDEN)
    await settings.store.apply(key, DevAccess(body.enabled))


# In the body, since access logs and traces keep the address and this is a phone number.
@router.post('/unblock', status_code=HTTPStatus.NO_CONTENT)
async def unblock(body: MemberBody, settings: Settings, key: Key, _role: Writer) -> None:
    await settings.unblock(key, body.member)


async def _toggle(
    settings: ChatSettings, key: ChatKey, command: str, *, enabled: bool | None
) -> None:
    try:
        await settings.toggle(key, command, enabled=enabled)
    except UnknownCommandError as error:
        raise HTTPException(HTTPStatus.NOT_FOUND) from error
