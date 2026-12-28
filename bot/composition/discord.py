from functools import partial

from bot.adapters.discord.announcements import DiscordAnnouncements
from bot.adapters.discord.bot import DiscordBot
from bot.adapters.discord.channels import channels, leave_guild, servers
from bot.adapters.discord.member_standing import group_name, standing
from bot.application.announcements.announcement_pace import SteadyPace
from bot.application.announcements.announcement_route import AnnouncementRoute
from bot.composition.runtime import Runtime
from bot.domain.models.command.config import Platform
from bot.infrastructure.platform.platform_supervisor import Shutdown
from bot.settings import Settings


async def connect_discord(settings: Settings, runtime: Runtime) -> Shutdown:
    core, chats = runtime.core, runtime.chats
    discord_bot = DiscordBot(settings.discord_server_guild_id, core, chats)
    await discord_bot.start(settings.discord_token)
    client = discord_bot.client
    core.roles.register(Platform.DISCORD, partial(standing, client))
    core.group_names.register(Platform.DISCORD, partial(group_name, client))
    chats.register(Platform.DISCORD, partial(channels, client), partial(leave_guild, client))
    sender = DiscordAnnouncements(client)
    runtime.announcements.register(
        Platform.DISCORD,
        AnnouncementRoute(sender.to_group, sender.to_person, sender.retract, SteadyPace()),
        partial(servers, client),
    )
    return discord_bot.stop
