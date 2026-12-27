from bot.adapters.discord.bot import DiscordBot
from bot.application.announcements.announcement_pace import SteadyPace
from bot.application.announcements.announcement_route import AnnouncementRoute
from bot.composition.runtime import Runtime
from bot.domain.models.command.config import Platform
from bot.infrastructure.platform.platform_supervisor import Shutdown
from bot.settings import Settings


async def connect_discord(settings: Settings, runtime: Runtime) -> Shutdown:
    core, chats = runtime.core, runtime.chats
    discord_bot = DiscordBot(settings.discord_server_guild_id, core, chats)
    discord_bot.register_commands()
    await discord_bot.start(settings.discord_token)
    core.roles.register(Platform.DISCORD, discord_bot.standing)
    core.group_names.register(Platform.DISCORD, discord_bot.group_name)
    chats.register(Platform.DISCORD, discord_bot.channels, discord_bot.leave)
    sender = discord_bot.announcements()
    runtime.announcements.register(
        Platform.DISCORD,
        AnnouncementRoute(sender.to_group, sender.to_person, sender.retract, SteadyPace()),
        sender.servers,
    )
    return discord_bot.stop
