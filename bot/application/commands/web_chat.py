import asyncio
from collections.abc import Awaitable, Callable
from functools import singledispatchmethod
from typing import ClassVar

import httpx
import structlog

from bot.application.commands.bot_switches import BotSwitches
from bot.application.commands.command_text import CommandText
from bot.data.bot.web_chat import WEB, WEB_COMMANDS
from bot.domain.commands.base import Command
from bot.domain.constants import WEB_CHAT_FLAG
from bot.domain.exceptions import BotError
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import CommandScope
from bot.domain.models.contents.audio_content import AudioContent
from bot.domain.models.contents.media_source import Buffer, MediaUrl
from bot.domain.models.contents.message import ImageContent, TextContent
from bot.domain.models.contents.web_answer import AnswerKind, Part, WebAnswer
from bot.domain.models.usage.moment import Origin
from bot.domain.shared.command_registry import CommandRegistry
from bot.infrastructure.outside.http_client import HttpClient, ResponseTooLargeError

logger = structlog.get_logger()


class WebChatBusyError(Exception):
    """Too many visitors are running a command now."""


class WebChat:
    """Runs a few of the bot's commands for people with no account (ADR 0020)."""

    AT_ONCE: ClassVar[int] = 2
    TIMEOUT_SECONDS: ClassVar[float] = 15
    IMAGE_MAX_BYTES: ClassVar[int] = 3 * 1024 * 1024
    # A preview of 30 seconds takes half of it, and a whole song never fits.
    AUDIO_MAX_BYTES: ClassVar[int] = 1024 * 1024
    # Not even their names are given away.
    _SECRET: ClassVar[frozenset[CommandScope]] = frozenset(
        {CommandScope.NSFW, CommandScope.DEV, CommandScope.DISABLED}
    )

    _MAINTENANCE_TEXT: ClassVar[str] = 'Estou em manutenção e já volto. 🛠️'
    _OFF_TEXT: ClassVar[str] = 'Esse comando está desligado por enquanto. 🚧'
    _SLOW_TEXT: ClassVar[str] = 'Demorou demais e eu desisti. Tenta de novo! 😴'
    _BROKEN_TEXT: ClassVar[str] = 'Deu ruim aqui do meu lado. Tenta outro comando! 😵'
    _NO_IMAGE_TEXT: ClassVar[str] = 'A imagem não chegou. 😕'
    _NO_AUDIO_TEXT: ClassVar[str] = 'O áudio não chegou. 😕'
    _LONG_AUDIO_TEXT: ClassVar[str] = (
        'Esse áudio é grande demais pra cá. No grupo eu mando inteiro. 🎧'
    )

    def __init__(
        self,
        registry: CommandRegistry,
        switches: BotSwitches,
        fetch: Callable[[str, int], Awaitable[bytes]] = HttpClient.get_capped,
    ) -> None:
        self._registry = registry
        self._switches = switches
        self._fetch = fetch
        self._running = asyncio.Semaphore(self.AT_ONCE)

    @property
    def is_open(self) -> bool:
        return self._switches.current.off(WEB_CHAT_FLAG, WEB) is None

    async def answer(self, text: str, origin: Origin) -> WebAnswer:
        # One conversation for every visitor, since nothing about them reaches the command.
        _, data = CommandText.split_batch(
            CommandData(text=text, jid=WEB, sender_jid=WEB, platform=WEB, origin=origin)
        )
        command = self._registry.get_strategy(data.text)
        if command is None or command.config.scope in self._SECRET:
            return WebAnswer(AnswerKind.UNKNOWN)
        name = command.config.name
        if name not in WEB_COMMANDS:
            return WebAnswer(AnswerKind.GROUP_ONLY, command=name)
        if reason := self._off(command):
            return WebAnswer(AnswerKind.OFF, (Part(reason),), name)
        if self._running.locked():
            raise WebChatBusyError
        async with self._running:
            return WebAnswer(AnswerKind.REPLY, await self._run(command, data), name)

    def _off(self, command: Command) -> str | None:
        current = self._switches.current
        if current.maintenance.enabled:
            return current.maintenance.message or self._MAINTENANCE_TEXT
        flag = current.off(command.config.name, WEB)
        return (flag.reason or self._OFF_TEXT) if flag else None

    async def _run(self, command: Command, data: CommandData) -> tuple[Part, ...]:
        try:
            async with asyncio.timeout(self.TIMEOUT_SECONDS):
                messages = await command.run(data)
                parts = [await self._part(message.content) for message in messages]
                return tuple(parts)
        except BotError as error:
            return (Part(error.user_message),)
        except TimeoutError:
            return (Part(self._SLOW_TEXT),)
        except Exception as error:  # noqa: BLE001
            # Only the type: an httpx message carries the URL, query secrets and all.
            error_type = type(error).__name__
            logger.warning('web_chat_failed', command=command.config.name, error_type=error_type)
            return (Part(self._BROKEN_TEXT),)

    @singledispatchmethod
    async def _part(self, content: object) -> Part:
        raise TypeError(type(content).__name__)

    @_part.register
    async def _text(self, content: TextContent) -> Part:
        return Part(content.text)

    @_part.register
    async def _image(self, content: ImageContent) -> Part:
        caption = content.caption or ''
        try:
            return Part(caption, await self._media(content.source, self.IMAGE_MAX_BYTES))
        except httpx.HTTPError, ResponseTooLargeError:
            return Part(f'{caption}\n\n{self._NO_IMAGE_TEXT}'.strip())

    @_part.register
    async def _audio(self, content: AudioContent) -> Part:
        try:
            return Part(audio=await self._media(content.source, self.AUDIO_MAX_BYTES))
        except ResponseTooLargeError:
            return Part(self._LONG_AUDIO_TEXT)
        except httpx.HTTPError:
            return Part(self._NO_AUDIO_TEXT)

    async def _media(self, source: MediaUrl | Buffer, max_bytes: int) -> bytes:
        if not isinstance(source, MediaUrl):
            return source.data
        # Fetched here, so the visitor's browser never talks to whoever hosts it.
        try:
            return await self._fetch(source.url, max_bytes)
        except (httpx.HTTPError, ResponseTooLargeError) as error:
            logger.warning('web_chat_media_failed', error_type=type(error).__name__)
            raise
