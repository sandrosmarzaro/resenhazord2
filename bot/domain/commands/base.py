import asyncio
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import ClassVar

import structlog
from opentelemetry import trace
from opentelemetry.trace import StatusCode, Tracer

from bot.adapters.whatsapp.port import WhatsAppPort
from bot.domain.builders.reply import Reply
from bot.domain.exceptions import BotError, ExternalServiceError
from bot.domain.models.command_data import CommandData
from bot.domain.models.message import BotMessage, MediaContent
from bot.domain.parsers.command_parser import CommandParser
from bot.domain.services.voice_note import VoiceNote
from bot.domain.transient_errors import is_transient
from bot.infrastructure.command_run import CommandRun

logger = structlog.get_logger()


class ArgType(StrEnum):
    NONE = 'none'
    REQUIRED = 'required'
    OPTIONAL = 'optional'


class Flag(StrEnum):
    DM = 'dm'
    SHOW = 'show'
    STATUS = 'status'


class Platform(StrEnum):
    WHATSAPP = 'whatsapp'
    DISCORD = 'discord'
    TELEGRAM = 'telegram'
    ALL = 'all'

    @classmethod
    def supports(cls, declared: list['Platform'], target: 'Platform | str') -> bool:
        return cls.ALL in declared or target in declared


class Category(StrEnum):
    RANDOM = 'random'
    DOWNLOAD = 'download'
    GROUP = 'group'
    INFORMATION = 'info'
    OTHER = 'other'


class CommandScope(StrEnum):
    PUBLIC = 'public'
    INTERNAL = 'internal'
    DISABLED = 'disabled'
    ADMIN = 'admin'
    NSFW = 'nsfw'
    DEV = 'dev'


@dataclass(frozen=True)
class OptionDef:
    name: str
    values: list[str] = field(default_factory=list)
    pattern: str | None = None
    description: str | None = None


@dataclass(frozen=True)
class CommandConfig:
    name: str
    aliases: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    options: list[OptionDef] = field(default_factory=list)
    args: ArgType = ArgType.NONE
    args_pattern: str | None = None
    args_label: str | None = None
    scope: CommandScope = CommandScope.PUBLIC
    group_only: bool = False
    category: Category | None = None
    platforms: list[Platform] = field(default_factory=lambda: [Platform.WHATSAPP])
    # Runs alone, from match until its reply is published, to bound peak memory.
    exclusive: bool = False
    # Its reply is only for who asked: each adapter answers in private, and the agent,
    # whose replies are public, never gets it as a tool.
    private: bool = False
    # The status flag posts the media to the group status and still sends it to the chat.
    status_keeps_chat: bool = False

    # Every command whose media can go out without view-once can also go out as a
    # group status, so the one flag implies the other.
    def __post_init__(self) -> None:
        if Flag.SHOW in self.flags and Flag.STATUS not in self.flags:
            object.__setattr__(self, 'flags', [*self.flags, Flag.STATUS])


@dataclass
class ParsedCommand:
    command_name: str
    flags: set[str] = field(default_factory=set)
    options: dict[str, str] = field(default_factory=dict)
    rest: str = ''

    def number(self, option: str) -> int:
        digits = ''.join(filter(str.isdigit, self.options.get(option, '')))
        return int(digits or 0)


type EndListener = Callable[[CommandConfig, CommandData, BaseException | None], None]


class Command(ABC):
    # The one span every platform's run goes through: spanmetrics turns its
    # dimensions into per-command, per-platform latency and error rate.
    _TRACER: ClassVar[Tracer] = trace.get_tracer(__name__)
    _OUTCOME: ClassVar[str] = 'command.outcome'
    _MS_PER_SECOND: ClassVar[int] = 1000
    STATUS_ONLY_IN_GROUPS: ClassVar[str] = 'O *status* só funciona em grupo do WhatsApp! 📸'
    UPSTREAM_UNAVAILABLE: ClassVar[str] = (
        'O serviço desse comando não respondeu, tenta de novo daqui a pouco! ⏳'
    )

    def __init__(self, whatsapp: WhatsAppPort | None = None) -> None:
        self._whatsapp = whatsapp
        self._parser: CommandParser | None = None
        # Told of every run that succeeds, on every platform.
        self._on_success: Callable[[CommandConfig, CommandData], None] | None = None
        # Told of every run that ends, with what broke it. A user's mistake breaks nothing.
        self._on_end: list[EndListener] = []

    @property
    def parser(self) -> CommandParser:
        if self._parser is None:
            self._parser = CommandParser(self.config)
        return self._parser

    @property
    @abstractmethod
    def config(self) -> CommandConfig: ...

    @property
    @abstractmethod
    def menu_description(self) -> str: ...

    def matches(self, text: str) -> bool:
        return self.parser.matches(text)

    def parse(self, text: str) -> ParsedCommand:
        return self.parser.parse(text)

    # Per run, for a command whose memory cost depends on its input (,stic with a link).
    def is_exclusive(self, data: CommandData) -> bool:
        return self.config.exclusive

    async def run(self, data: CommandData) -> list[BotMessage]:
        attributes = {
            'command.name': self.config.name,
            'platform': data.platform or Platform.WHATSAPP,
            'chat_type': 'group' if data.is_group else 'private',
        }
        started = time.monotonic()
        run = CommandRun(self.config.name, data.text)
        outcome, error_type, failure = 'success', None, None
        # Exceptions are classified by hand: the automatic record would put the
        # message, URL and query secrets included, on a span Tempo keeps unscrubbed.
        with self._TRACER.start_as_current_span(
            'command.run',
            attributes=attributes,
            record_exception=False,
            set_status_on_exception=False,
        ) as span:
            try:
                return await self._run(data)
            except ExternalServiceError as error:
                outcome, error_type, failure = 'external_error', type(error).__name__, error
                raise
            except BotError as error:
                outcome, failure = 'bot_error', error
                raise
            except asyncio.CancelledError:
                outcome = 'cancelled'
                raise
            except Exception as error:
                outcome, error_type, failure = 'unexpected_error', type(error).__name__, error
                raise
            finally:
                span.set_attribute(self._OUTCOME, outcome)
                if error_type:
                    span.set_status(StatusCode.ERROR, error_type)
                # The one event per command, same fields on every platform, for an
                # agent or a dashboard to query without knowing the call sites.
                logger.info(
                    'command_completed',
                    command=self.config.name,
                    platform=attributes['platform'],
                    chat_type=attributes['chat_type'],
                    chat=data.jid,
                    outcome=outcome,
                    error_type=error_type,
                    duration_ms=round((time.monotonic() - started) * self._MS_PER_SECOND),
                )
                run.end(span, outcome, failure, self.parser)
                self._tell(data, outcome, failure if error_type else None)

    def _tell(self, data: CommandData, outcome: str, broken: BaseException | None) -> None:
        if outcome == 'success' and self._on_success:
            self._on_success(self.config, data)
        if outcome != 'cancelled':
            for listener in self._on_end:
                listener(self.config, data, broken)

    async def _run(self, data: CommandData) -> list[BotMessage]:
        if self.config.group_only and not data.is_group:
            return [Reply.to(data).text('Ah, esse comando só funciona em grupo! 😊')]
        parsed = self.parser.parse(data.text)
        if Flag.STATUS in parsed.flags and not self._in_whatsapp_group(data):
            return [Reply.to(data).text(self.STATUS_ONLY_IN_GROUPS)]
        try:
            executed = await self.execute(data, parsed)
        except Exception as error:
            if not is_transient(error):
                raise
            # Raised as the error the broker's retry ladder answers. Only the type in
            # the detail: an httpx message carries the URL, query secrets and all.
            raise ExternalServiceError(
                self.UPSTREAM_UNAVAILABLE, detail=type(error).__name__
            ) from error
        messages = self._apply_flags(data, parsed, executed)
        return [await VoiceNote.for_status(message) for message in messages]

    @staticmethod
    def _in_whatsapp_group(data: CommandData) -> bool:
        return data.is_group and (data.platform or Platform.WHATSAPP) == Platform.WHATSAPP

    @abstractmethod
    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]: ...

    @property
    def whatsapp(self) -> WhatsAppPort:
        if self._whatsapp is None:
            msg = f'{type(self).__name__} requires WhatsAppPort but none was injected'
            raise RuntimeError(msg)
        return self._whatsapp

    async def _get_media(self, data: CommandData) -> bytes:
        """Return proactively-downloaded media buffer, or fall back to wa_call."""
        if data.media_buffer is not None:
            return data.media_buffer
        if data.message_id is None or data.media_source is None:
            msg = 'No media buffer and no message_id/media_source to download from'
            raise RuntimeError(msg)
        return await self.whatsapp.download_media(data.message_id, data.media_source)

    def _apply_flags(
        self, data: CommandData, parsed: ParsedCommand, messages: list[BotMessage]
    ) -> list[BotMessage]:
        if Flag.STATUS not in parsed.flags:
            return [self._to_chat(data, parsed, message) for message in messages]
        if not self.config.status_keeps_chat:
            return [self._to_status(message) for message in messages]
        # Only the media goes up: a text reply, such as a search that found nothing,
        # belongs in the chat alone.
        statuses = [
            self._to_status(message)
            for message in messages
            if isinstance(message.content, MediaContent)
        ]
        return [*(self._to_chat(data, parsed, message) for message in messages), *statuses]

    def _to_chat(self, data: CommandData, parsed: ParsedCommand, message: BotMessage) -> BotMessage:
        if Flag.DM in parsed.flags and data.participant:
            message.jid = data.participant
        if Flag.SHOW in parsed.flags and isinstance(message.content, MediaContent):
            message.content.view_once = False
        return message

    # A copy, so the chat copy keeps its own view-once. Both share the media itself.
    def _to_status(self, message: BotMessage) -> BotMessage:
        status = replace(message, content=replace(message.content), group_status=True)
        if isinstance(status.content, MediaContent):
            status.content.view_once = False
        return status
