from bot.adapters.telegram.bot import TelegramBot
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
    core.roles.register(Platform.TELEGRAM, telegram_bot.standing)
    core.group_names.register(Platform.TELEGRAM, telegram_bot.group_name)
    chats.register(Platform.TELEGRAM, telegram_bot.groups, telegram_bot.leave)
    sender = telegram_bot.announcements()
    runtime.announcements.register(
        Platform.TELEGRAM,
        AnnouncementRoute(sender.send, sender.send, sender.retract, SteadyPace()),
    )
    return telegram_bot.stop
