import discord
import structlog

from bot.adapters.discord.channels import writable_channel
from bot.application.chats.chat_directory import ChatDirectory
from bot.data.bot.welcome_messages import DISCORD_WELCOME
from bot.domain.models.command.config import Platform

logger = structlog.get_logger()


class DiscordGuildWelcome:
    def __init__(self, chats: ChatDirectory) -> None:
        self._chats = chats

    # Named for the discord.py events, so client.event() registers them as they are.
    async def on_guild_join(self, guild: discord.Guild) -> None:
        await self._chats.refresh(Platform.DISCORD)
        channel = writable_channel(guild)
        if channel is None:
            logger.info('discord_guild_welcome_skipped', guild_id=guild.id)
            return
        await channel.send(DISCORD_WELCOME)

    async def on_guild_remove(self, _guild: discord.Guild) -> None:
        await self._chats.refresh(Platform.DISCORD)
