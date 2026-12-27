import asyncio
from collections import defaultdict
from collections.abc import Awaitable, Callable
from time import monotonic
from typing import ClassVar

import structlog

from bot.domain.models.chats.known_chat import KnownChat
from bot.domain.models.command.config import Platform
from bot.infrastructure.database.chat_store import SqlChatStore

logger = structlog.get_logger()

# The groups the platform says the bot is in, by id, given the ones already known.
type ChatLister = Callable[[list[str]], Awaitable[dict[str, str]]]
type ChatLeaver = Callable[[str], Awaitable[None]]


class ChatUnavailableError(Exception):
    """Raised when the platform didn't let the bot leave a group."""


class ChatDirectory:
    """Keeps the list of groups the bot is in as the platforms tell it."""

    # What changes in between comes from the platforms' own events.
    REFRESH_SECONDS: ClassVar[int] = 86_400
    RETRY_SECONDS: ClassVar[int] = 600
    CHECK_SECONDS: ClassVar[int] = 30
    TIMEOUT_SECONDS: ClassVar[int] = 60

    def __init__(self, store: SqlChatStore) -> None:
        self._store = store
        self._platforms: dict[Platform, tuple[ChatLister, ChatLeaver]] = {}
        self._due_at: dict[Platform, float] = {}
        # Kept until a list is saved: Telegram never tells again which groups the bot is in.
        self._joined: defaultdict[Platform, set[str]] = defaultdict(set)
        # Without it, an older list could be saved over a newer one.
        self._changing: defaultdict[Platform, asyncio.Lock] = defaultdict(asyncio.Lock)

    def register(self, platform: Platform, lister: ChatLister, leaver: ChatLeaver) -> None:
        self._platforms[platform] = (lister, leaver)
        self._due_at[platform] = 0.0

    async def refresh(self, platform: Platform, *joined: str) -> bool:
        """Read the platform's groups again. False when it didn't answer, and nothing changes."""
        lister, _ = self._platforms[platform]
        self._joined[platform].update(joined)
        async with self._changing[platform]:
            refreshed = await self._refresh(platform, lister)
        wait = self.REFRESH_SECONDS if refreshed else self.RETRY_SECONDS
        self._due_at[platform] = monotonic() + wait
        return refreshed

    async def refresh_all(self) -> list[Platform]:
        """Read every platform's groups again, and tell which ones didn't answer."""
        platforms = list(self._platforms)
        answers = await asyncio.gather(*(self.refresh(platform) for platform in platforms))
        return [
            platform for platform, answered in zip(platforms, answers, strict=True) if not answered
        ]

    async def leave(self, actor: str, chat: KnownChat) -> None:
        async with self._changing[chat.platform]:
            try:
                _, leaver = self._platforms[chat.platform]
                async with asyncio.timeout(self.TIMEOUT_SECONDS):
                    await leaver(chat.native_id)
            except Exception as error:
                logger.warning('chat_not_left', error_type=type(error).__name__)
                raise ChatUnavailableError from error
            await self._store.leave(actor, chat)

    async def run(self) -> None:
        while True:
            for platform, due_at in self._due_at.copy().items():
                if monotonic() >= due_at:
                    await self.refresh(platform)
            await asyncio.sleep(self.CHECK_SECONDS)

    async def _refresh(self, platform: Platform, lister: ChatLister) -> bool:
        joined = frozenset(self._joined[platform])
        try:
            async with asyncio.timeout(self.TIMEOUT_SECONDS):
                known = await self._store.names(platform)
                found = await lister(list(dict.fromkeys([*known, *sorted(joined)])))
            await self._store.replace(platform, found)
            self._joined[platform] -= joined
        except Exception:
            # Whatever broke, the last list is better than none.
            logger.warning('chats_not_refreshed', platform=platform, exc_info=True)
            return False
        return True
