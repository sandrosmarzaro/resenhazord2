import asyncio
from collections.abc import Callable, Coroutine
from functools import partial
from typing import Any, ClassVar

import aiohttp
import discord
import structlog
from discord import app_commands

from bot.adapters.discord.agent_router import DiscordAgentRouter
from bot.adapters.discord.announcements import announce, announce_to_person, servers
from bot.adapters.discord.channels import channels, leave_guild
from bot.adapters.discord.guild_welcome import DiscordGuildWelcome
from bot.adapters.discord.handler import DiscordInteractionHandler
from bot.adapters.discord.member_standing import group_name, standing
from bot.adapters.discord.renderer import DiscordResponseRenderer
from bot.adapters.discord.slash_register import DiscordSlashRegistrar
from bot.application.announcement_pace import SteadyPace
from bot.application.announcer import AnnouncementRoute
from bot.application.bot_core import BotCore
from bot.application.chat_directory import ChatDirectory
from bot.domain.commands.base import Platform
from bot.domain.models.member_session import MemberRole
from bot.infrastructure.platform_supervisor import PlatformAuthenticationError

logger = structlog.get_logger()

OnMessageCallback = Callable[[discord.Message], Coroutine[Any, Any, None]]


class DiscordBot:
    MAX_SYNC_RETRIES: ClassVar[int] = 5
    SYNC_RETRY_DELAY_SECS: ClassVar[float] = 3.0
    RECONNECT_INITIAL_DELAY_SECS: ClassVar[float] = 5.0
    RECONNECT_MAX_DELAY_SECS: ClassVar[float] = 300.0

    def __init__(self, guild_id: str, core: BotCore, chats: ChatDirectory) -> None:
        self._guild = discord.Object(id=int(guild_id))
        intents = discord.Intents(guilds=True, messages=True, message_content=True)
        self._client = discord.Client(intents=intents)
        self._tree = app_commands.CommandTree(self._client)
        self._handler = DiscordInteractionHandler(core)
        self._renderer = DiscordResponseRenderer()
        self._router = DiscordAgentRouter(core, self._renderer)
        self._registrar = DiscordSlashRegistrar(self._tree, self._handler, core.registry)
        self._welcome = DiscordGuildWelcome(chats)
        self._connection: asyncio.Task[None] | None = None
        self._setup_events()

    def register_commands(self) -> None:
        self._registrar.register_all()

    async def start(self, token: str) -> None:
        try:
            await self._client.login(token)
        except BaseException as error:
            await self._client.close()
            if isinstance(error, discord.LoginFailure):
                raise PlatformAuthenticationError(Platform.DISCORD) from error
            raise
        self._connection = asyncio.create_task(self._stay_connected())

    async def stop(self) -> None:
        await self._client.close()
        if self._connection is not None:
            self._connection.cancel()

    async def standing(self, chat: str, person: str) -> MemberRole | None:
        return await standing(self._client, chat, person)

    async def group_name(self, chat: str) -> str | None:
        return await group_name(self._client, chat)

    async def channels(self, known: list[str]) -> dict[str, str]:
        return await channels(self._client, known)

    async def leave(self, chat: str) -> None:
        await leave_guild(self._client, chat)

    async def servers(self, chats: list[str]) -> dict[str, str]:
        return await servers(self._client, chats)

    def announcement_route(self) -> AnnouncementRoute:
        return AnnouncementRoute(
            partial(announce, self._client), partial(announce_to_person, self._client), SteadyPace()
        )

    async def _stay_connected(self) -> None:
        # connect() reconnects on its own once a session exists, but dies when the
        # first handshake fails: discord.py then reads ws.sequence while ws is None.
        delay = self.RECONNECT_INITIAL_DELAY_SECS
        while True:
            try:
                await self._client.connect()
            except Exception:
                logger.exception('discord_connection_lost', retry_in=delay)
                await asyncio.sleep(delay)
                delay = min(delay * 2, self.RECONNECT_MAX_DELAY_SECS)
                continue
            return

    def _setup_events(self) -> None:
        client = self._client
        guild = self._guild

        client.event(self._make_on_ready())
        client.event(self._make_on_message(client, guild))
        client.event(self._welcome.on_guild_join)
        client.event(self._welcome.on_guild_remove)

    def _make_on_ready(self) -> Callable[[], Coroutine[Any, Any, None]]:
        client = self._client
        tree = self._tree

        async def on_ready() -> None:
            await self._sync_with_retries(client, tree)

        return on_ready

    def _make_on_message(self, client: discord.Client, guild: discord.Object) -> OnMessageCallback:
        router = self._router

        async def on_message(message: discord.Message) -> None:
            if message.author == client.user or not message.content:
                return
            if message.guild is None:
                await router.handle_dm(message)
                return
            if message.guild.id != guild.id:
                return
            if not self._mentions_bot(client, message):
                return
            await router.handle_mention(message)

        return on_message

    @staticmethod
    def _mentions_bot(client: discord.Client, message: discord.Message) -> bool:
        app_user = client.user
        if app_user is None:
            return False
        bot_mention = f'<@{app_user.id}>'
        return bot_mention in message.content or f'@{app_user.name}' in message.content

    async def _sync_with_retries(
        self,
        client: discord.Client,
        tree: app_commands.CommandTree,
    ) -> None:
        for attempt in range(1, self.MAX_SYNC_RETRIES + 1):
            try:
                synced = await tree.sync()
                for guild in client.guilds:
                    await self._clear_guild_commands(tree, guild)
            except aiohttp.ClientConnectorError:
                if attempt == self.MAX_SYNC_RETRIES:
                    logger.exception('discord_sync_failed', attempts=attempt)
                    return
                delay = self.SYNC_RETRY_DELAY_SECS * attempt
                logger.warning(
                    'discord_sync_retry',
                    attempt=attempt,
                    retry_in=delay,
                )
                await asyncio.sleep(delay)
                continue
            logger.info(
                'discord_connected',
                tag=str(client.user),
                synced_commands=[c.name for c in synced],
            )
            return

    @staticmethod
    async def _clear_guild_commands(tree: app_commands.CommandTree, guild: discord.Guild) -> None:
        # Commands were once synced per guild too. The tree holds no guild commands, so
        # this overwrites those stale duplicates with nothing.
        try:
            await tree.sync(guild=guild)
        except discord.Forbidden:
            logger.warning('discord_guild_clear_refused', guild_id=guild.id)
