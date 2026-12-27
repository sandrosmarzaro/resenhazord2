from pydantic import BaseModel, ConfigDict, Field

from bot.application.commands.switchable_commands import Switchable
from bot.data.platform.panel import MAX_LISTED
from bot.domain.models.chats.switches import Flag
from bot.domain.models.command.config import Platform
from bot.infrastructure.broker.dead_letters import LetterAction
from bot.infrastructure.platform.platform_supervisor import PlatformStatus


class PlatformResponse(BaseModel):
    name: Platform
    status: PlatformStatus


class DeadLetterActions(BaseModel):
    model_config = ConfigDict(extra='forbid')

    # By id, so a command the owner never saw is never touched.
    actions: dict[str, LetterAction] = Field(min_length=1, max_length=MAX_LISTED)


class FlagsResponse(BaseModel):
    commands: list[Switchable]
    # Only the ones that were set. A command without a flag is on.
    flags: list[Flag]


class FlagBody(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    enabled: bool
    platform: Platform = Platform.ALL
    reason: str = Field(default='', max_length=300)


class MaintenanceBody(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    enabled: bool
    message: str = Field(default='', max_length=500)


class SuggestionBody(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    text: str = Field(min_length=3, max_length=200, repr=False)
    command: str = Field(min_length=1, max_length=100, repr=False)


class ApprovalBody(BaseModel):
    model_config = ConfigDict(extra='forbid')

    # Instead of the item's own. A denied item needs it.
    command: str | None = Field(default=None, min_length=1, max_length=200)
