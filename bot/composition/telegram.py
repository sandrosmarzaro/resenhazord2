from functools import partial

from bot.adapters.telegram.announcements import TelegramAnnouncements
from bot.adapters.telegram.bot import TelegramBot
from bot.adapters.telegram.groups import group_name, groups, leave
from bot.adapters.telegram.members import TelegramMembers
from bot.application.announcements.announcement_pace import SteadyPace
from bot.application.announcements.announcement_route import AnnouncementRoute
from bot.composition.runtime import Runtime
from bot.domain.models.command.config import Platform
from bot.infrastructure.platform.platform_supervisor import Shutdown
from bot.settings import Settings


async def connect_telegram(settings: Settings, runtime: Runtime) -> Shutdown:
    core, chats = runtime.core, runtime.chats
    # A fresh bot per attempt: a half-initialized one would re-register its handlers.
    telegram_bot = TelegramBot(settings.telegram_token, settings.telegram_bot_username, core, chats)
    await telegram_bot.start()
    client = telegram_bot.client
    core.roles.register(Platform.TELEGRAM, TelegramMembers(client).standing)
    core.group_names.register(Platform.TELEGRAM, partial(group_name, client))
    chats.register(Platform.TELEGRAM, partial(groups, client), partial(leave, client))
    sender = TelegramAnnouncements(client)
    runtime.announcements.register(
        Platform.TELEGRAM,
        AnnouncementRoute(sender.send, sender.send, sender.retract, SteadyPace()),
    )
    return telegram_bot.stop
