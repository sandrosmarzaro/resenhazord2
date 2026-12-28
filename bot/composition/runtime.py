from dataclasses import dataclass

from redis.asyncio import Redis

from bot.application.announcements.announcements import Announcements
from bot.application.chats.chat_directory import ChatDirectory
from bot.application.chats.people import People
from bot.application.commands.bot_core import BotCore
from bot.infrastructure.outside.media_links import MediaLinks
from bot.settings import Settings


@dataclass(frozen=True, slots=True)
class Runtime:
    """What every platform plugs into when it connects."""

    core: BotCore
    people: People
    chats: ChatDirectory
    announcements: Announcements
    media_links: MediaLinks | None = None


def redis_client(settings: Settings) -> Redis | None:
    return Redis.from_url(settings.redis_url) if settings.redis_url else None
