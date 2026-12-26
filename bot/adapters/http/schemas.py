from pydantic import BaseModel, ConfigDict, Field

from bot.application.chat_settings import CommandState
from bot.domain.commands.base import Platform
from bot.domain.models.chat_config import ChatPolicy
from bot.domain.models.member_session import MemberRole
from bot.infrastructure.platform_supervisor import PlatformStatus


class CommandPayload(BaseModel):
    text: str
    jid: str
    sender_jid: str
    participant: str | None = None
    is_group: bool = False
    expiration: int | None = None
    mentioned_jids: list[str] = []
    quoted_message_id: str | None = None
    quoted_text: str | None = None
    media_type: str | None = None
    media_source: str | None = None
    media_is_animated: bool = False
    media_caption: str | None = None
    message_id: str | None = None
    push_name: str | None = None


class PlatformResponse(BaseModel):
    name: Platform
    status: PlatformStatus


class LoginToken(BaseModel):
    model_config = ConfigDict(extra='forbid')

    token: str = Field(repr=False)


class MeResponse(BaseModel):
    chat: str
    role: MemberRole


class ConfigResponse(BaseModel):
    policy: ChatPolicy
    dev_admin: bool
    commands: list[CommandState]
    blocked: list[str]


class SwitchBody(BaseModel):
    model_config = ConfigDict(extra='forbid')

    enabled: bool


class PolicyBody(BaseModel):
    model_config = ConfigDict(extra='forbid')

    policy: ChatPolicy


class MemberBody(BaseModel):
    model_config = ConfigDict(extra='forbid')

    member: str = Field(repr=False)


class ReplayBody(BaseModel):
    model_config = ConfigDict(extra='forbid')

    # One at a time: an old command's reply may surprise its chat, so the owner picks.
    id: str = Field(min_length=1)
