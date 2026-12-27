from collections.abc import Awaitable, Callable, Iterable

import structlog

from bot.domain.models.chats.announcement import Target
from bot.domain.models.command.config import Platform
from bot.infrastructure.announcements.audience_store import SqlAudienceStore
from bot.infrastructure.announcements.subscriber_store import SqlSubscriberStore

logger = structlog.get_logger()

# The server each of these channels is in, by channel.
type ServerFinder = Callable[[list[str]], Awaitable[dict[str, str]]]


class AudienceUnavailableError(Exception):
    """Raised while a platform isn't connected or can't say who would get an announcement."""


class AnnouncementAudience:
    """Who gets it: the groups that didn't turn it off, and who asked for it in private."""

    def __init__(
        self, store: SqlAudienceStore, subscribers: SqlSubscriberStore | None = None
    ) -> None:
        self._store = store
        self._subscribers = subscribers
        self._platforms: dict[Platform, ServerFinder | None] = {}

    def register(self, platform: Platform, servers: ServerFinder | None = None) -> None:
        self._platforms[platform] = servers

    async def of(self, platforms: Iterable[Platform]) -> list[Target]:
        return [target for platform in platforms for target in await self._on(platform)]

    async def reach(self) -> dict[Platform, int | None]:
        """How many chats each connected platform reaches. None when it can't say."""
        return {platform: await self._count(platform) for platform in self._platforms}

    async def _count(self, platform: Platform) -> int | None:
        try:
            return len(await self._on(platform))
        except AudienceUnavailableError:
            return None

    async def _on(self, platform: Platform) -> list[Target]:
        if platform not in self._platforms:
            raise AudienceUnavailableError(platform)
        groups = await self._groups(platform)
        people = await self._subscribers.targets(platform) if self._subscribers else []
        return groups + people

    async def _groups(self, platform: Platform) -> list[Target]:
        groups = await self._store.groups(platform)
        servers = self._platforms[platform]
        if servers is None:
            return [target for target, takes in groups if takes]
        try:
            server_of = await servers([target.native_id for target, _ in groups])
        except Exception as error:
            logger.warning('announcement_audience_unavailable', platform=platform, exc_info=True)
            raise AudienceUnavailableError(platform) from error
        return self._one_per_server(groups, server_of)

    @staticmethod
    def _one_per_server(
        groups: list[tuple[Target, bool]], server_of: dict[str, str]
    ) -> list[Target]:
        """A server with announcements off in any of its channels gets none."""
        refused = {server_of.get(target.native_id) for target, takes in groups if not takes}
        chosen: dict[str, Target] = {}
        for target, _ in groups:
            server = server_of.get(target.native_id)
            if server and server not in refused:
                chosen.setdefault(server, target)
        return list(chosen.values())
