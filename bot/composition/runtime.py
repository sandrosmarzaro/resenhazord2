from dataclasses import dataclass

from bot.application.announcements.announcements import Announcements
from bot.application.chats.chat_directory import ChatDirectory
from bot.application.chats.people import People
from bot.application.commands.bot_core import BotCore
from bot.infrastructure.outside.media_links import MediaLinks


@dataclass(frozen=True, slots=True)
class Runtime:
    """What every platform plugs into when it connects."""

    core: BotCore
    people: People
    chats: ChatDirectory
    announcements: Announcements
    media_links: MediaLinks | None = None
