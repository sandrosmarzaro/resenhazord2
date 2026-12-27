from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from bot.adapters.http.schemas.staff import PersonBody
from bot.application.chats.chat_settings import CommandState
from bot.domain.models.chats.chat_config import ChatPolicy
from bot.domain.models.command.config import Platform
from bot.domain.models.people.global_block import BlockKind, GlobalBlock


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


class BlockBody(PersonBody):
    kind: BlockKind


class ListedBlock(BaseModel):
    block: GlobalBlock
    # Only a group has one, while its platform can say it.
    name: str | None


class NamedGroup(BaseModel):
    platform: Platform
    id: str
    # Empty until the platform says it.
    name: str


class ListedChat(BaseModel):
    id: UUID
    platform: Platform
    # Empty until the platform says it.
    name: str
    last_seen_on: date | None
    uses: int


class ChatImport(BaseModel):
    # The platforms that didn't answer. Their lists stay as they were.
    failed: list[Platform]
