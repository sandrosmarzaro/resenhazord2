from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from bot.domain.models.command.config import Platform
from bot.domain.models.people.member_session import MemberRole
from bot.domain.models.people.owner_scope import OwnerScope

type OnePlatform = Literal[Platform.WHATSAPP, Platform.DISCORD, Platform.TELEGRAM]


class LoginToken(BaseModel):
    model_config = ConfigDict(extra='forbid')

    token: str = Field(repr=False)


class ChatChoice(BaseModel):
    model_config = ConfigDict(extra='forbid')

    # A choice, not an authority: the platform confirms the person is in the group.
    chat: str = Field(max_length=100)


class MeResponse(BaseModel):
    chat: str
    name: str
    role: MemberRole


class PersonBody(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    platform: OnePlatform
    # A phone number with the country code on WhatsApp, or the platform's user id.
    id: str = Field(min_length=1, max_length=64, repr=False)


class StaffEntry(BaseModel):
    allowed: bool


class StaffResponse(BaseModel):
    actor: str
    scopes: list[OwnerScope]
