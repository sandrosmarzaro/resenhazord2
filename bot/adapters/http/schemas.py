from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from bot.application.chats.chat_settings import CommandState
from bot.application.commands.switchable_commands import Switchable
from bot.domain.models.chats.chat_config import ChatPolicy
from bot.domain.models.chats.switches import Flag
from bot.domain.models.command.config import Platform
from bot.domain.models.contents.web_answer import AnswerKind
from bot.domain.models.people.global_block import BlockKind, GlobalBlock
from bot.domain.models.people.member_session import MemberRole
from bot.domain.models.people.owner_scope import OwnerScope
from bot.infrastructure.broker.dead_letters import DeadLetters, LetterAction
from bot.infrastructure.platform.platform_supervisor import PlatformStatus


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


class ChatChoice(BaseModel):
    model_config = ConfigDict(extra='forbid')

    # A choice, not an authority: the platform confirms the person is in the group.
    chat: str = Field(max_length=100)


class MeResponse(BaseModel):
    chat: str
    name: str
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


class SuggestionBody(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    text: str = Field(min_length=3, max_length=200, repr=False)
    command: str = Field(min_length=1, max_length=100, repr=False)


class ApprovalBody(BaseModel):
    model_config = ConfigDict(extra='forbid')

    # Instead of the item's own. A denied item needs it.
    command: str | None = Field(default=None, min_length=1, max_length=200)


class DeadLetterActions(BaseModel):
    model_config = ConfigDict(extra='forbid')

    # By id, so a command the owner never saw is never touched.
    actions: dict[str, LetterAction] = Field(min_length=1, max_length=DeadLetters.MAX_LISTED)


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


type OnePlatform = Literal[Platform.WHATSAPP, Platform.DISCORD, Platform.TELEGRAM]


class PersonBody(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    platform: OnePlatform
    # A phone number with the country code on WhatsApp, or the platform's user id.
    id: str = Field(min_length=1, max_length=64, repr=False)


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


class StaffEntry(BaseModel):
    allowed: bool


class StaffResponse(BaseModel):
    actor: str
    scopes: list[OwnerScope]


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


class AnnouncementBody(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    # What Telegram takes under an attachment, the smallest limit of the three.
    text: str = Field(min_length=1, max_length=1024)
    platforms: set[OnePlatform] = Field(min_length=1)


class NewAnnouncement(BaseModel):
    id: UUID


class ScheduleBody(BaseModel):
    model_config = ConfigDict(extra='forbid')

    at: AwareDatetime


class WebChatInfo(BaseModel):
    site_key: str


class VisitorCheck(BaseModel):
    model_config = ConfigDict(extra='forbid')

    # As long as Turnstile makes them.
    token: str = Field(max_length=2048, repr=False)


class WebChatMessage(BaseModel):
    model_config = ConfigDict(extra='forbid')

    text: str = Field(min_length=1, max_length=200)
    # The browser's, as in America/Sao_Paulo. It may be an old name that the server's list
    # no longer has, so only its shape is checked.
    timezone: str = Field(default='', max_length=64, pattern=r'^[\w+/-]*$')


class ChatPart(BaseModel):
    text: str
    # In base64. The browser finds out the format by itself.
    image: str | None
    # In base64, always MP3.
    audio: str | None


class WebChatAnswer(BaseModel):
    kind: AnswerKind
    parts: list[ChatPart]
