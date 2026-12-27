import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial

import structlog
from fastapi import FastAPI
from opentelemetry import metrics
from starlette.datastructures import State

from bot.application.agent.curation import Curation
from bot.application.announcements.announcement_audience import AnnouncementAudience
from bot.application.announcements.announcements import Announcements
from bot.application.announcements.announcer import Announcer
from bot.application.chats.chat_directory import ChatDirectory
from bot.application.chats.people import People
from bot.application.commands.switchable_commands import SwitchableCommands
from bot.application.usage.usage_copy import copy_hourly
from bot.composition.agent import example_index
from bot.composition.commands import register_all_commands, subscriber_store
from bot.composition.discord import connect_discord
from bot.composition.media import media_links, media_spool, sweep_media
from bot.composition.panel import member_auth, owner_auth, owner_contact, traffic_report, web_chat
from bot.composition.runtime import Runtime
from bot.composition.telegram import connect_telegram
from bot.composition.usage import health_log, usage_copies, usage_report
from bot.composition.whatsapp import connect_whatsapp, whatsapp_link
from bot.domain.models.command.config import Platform
from bot.infrastructure.agent.curation_store import SqlCurationStore
from bot.infrastructure.announcements.announcement_store import SqlAnnouncementStore
from bot.infrastructure.announcements.audience_store import SqlAudienceStore
from bot.infrastructure.announcements.delivery_store import SqlDeliveryStore
from bot.infrastructure.broker.dead_letters import DeadLetters
from bot.infrastructure.database.chat_store import SqlChatStore
from bot.infrastructure.database.database import Database
from bot.infrastructure.database.schema_migrator import SchemaMigrator
from bot.infrastructure.mongo.mongodb import MongoDBConnection
from bot.infrastructure.observability.runtime_metrics import LoopLagMonitor
from bot.infrastructure.platform.platform_supervisor import PlatformSupervisor
from bot.settings import Settings

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(settings: Settings, fastapi_app: FastAPI) -> AsyncIterator[None]:
    spool = media_spool(settings)
    core = register_all_commands(settings, spool.path)
    runtime = Runtime(
        core,
        People(),
        ChatDirectory(SqlChatStore()),
        _announcements(settings),
        media_links(settings, spool.path),
    )
    state = fastapi_app.state
    _open_routes(state, settings, runtime)
    await SchemaMigrator.upgrade(Database.engine())
    switches = core.config.switches
    # Loaded before the first command can arrive.
    await switches.reload()
    copies = usage_copies(settings, core.registry, runtime.people, state.web_chat)
    state.health_log = health_log(settings, core.registry)
    state.platforms = platforms = PlatformSupervisor()
    _start_platforms(platforms, settings, runtime)
    background = [
        asyncio.create_task(LoopLagMonitor(metrics.get_meter(__name__)).run()),
        asyncio.create_task(sweep_media(spool)),
        asyncio.create_task(state.curation.run()),
        asyncio.create_task(switches.run()),
        asyncio.create_task(runtime.chats.run()),
        asyncio.create_task(runtime.announcements.announcer.run()),
        asyncio.create_task(runtime.announcements.run()),
        asyncio.create_task(copy_hourly(*copies)),
    ]
    logger.info('app_started')
    try:
        yield
    finally:
        await _stop(background, platforms)


async def _stop(background: list[asyncio.Task[None]], platforms: PlatformSupervisor) -> None:
    for task in background:
        task.cancel()
    await asyncio.gather(*background, return_exceptions=True)
    try:
        await platforms.stop()
    finally:
        await MongoDBConnection.close()
        await Database.close()
    logger.info('app_stopped')


def _open_routes(state: State, settings: Settings, runtime: Runtime) -> None:
    """Give the endpoints what they read from the app's state."""
    core = runtime.core
    state.media_links = runtime.media_links
    state.owner_auth = owner_auth(settings)
    state.owner_contact = owner_contact(settings)
    state.member_auth = member_auth(settings, core)
    state.web_chat = web_chat(settings, core)
    state.traffic_report = traffic_report(settings)
    state.usage_report = usage_report(settings, core.registry)
    state.chat_settings = core.chat_settings
    state.group_names = core.group_names
    state.switches = core.config.switches
    state.switchable_commands = SwitchableCommands(core.registry)
    state.chats = runtime.chats
    state.people = runtime.people
    state.announcements = runtime.announcements
    state.curation = Curation(SqlCurationStore(), core.registry, example_index(settings))
    if settings.rabbitmq_url:
        state.dead_letters = DeadLetters(settings.rabbitmq_url)
        state.whatsapp_link = whatsapp_link(settings)


def _start_platforms(platforms: PlatformSupervisor, settings: Settings, runtime: Runtime) -> None:
    if settings.rabbitmq_url:
        # Broker outages heal on their own, so WhatsApp never gives up retrying.
        platforms.start(Platform.WHATSAPP, partial(connect_whatsapp, settings, runtime))
    if settings.discord_token and settings.discord_server_guild_id:
        platforms.start(Platform.DISCORD, partial(connect_discord, settings, runtime))
    if settings.telegram_token:
        platforms.start(Platform.TELEGRAM, partial(connect_telegram, settings, runtime))


def _announcements(settings: Settings) -> Announcements:
    subscribers = subscriber_store(settings)
    return Announcements(
        SqlAnnouncementStore(),
        AnnouncementAudience(SqlAudienceStore(), subscribers),
        Announcer(SqlAnnouncementStore(), SqlDeliveryStore(subscribers)),
    )
