"""FastAPI app factory — assembles routers and lifespan."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path
from urllib.parse import urlsplit

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from opentelemetry import metrics
from redis.asyncio import Redis

from bot.adapters.broker.command_consumer import CommandConsumer
from bot.adapters.broker.group_event_consumer import GroupEventConsumer
from bot.adapters.broker.session_event_consumer import SessionEventConsumer
from bot.adapters.discord.bot import DiscordBot
from bot.adapters.http.auth.member_auth import MemberAuth
from bot.adapters.http.auth.owner_auth import OwnerAuth
from bot.adapters.http.auth.web_chat_access import WebChatAccess
from bot.adapters.http.endpoints.media import router as media_router
from bot.adapters.http.endpoints.v1.bot.announcements import router as announcements_router
from bot.adapters.http.endpoints.v1.bot.curation import member_router as suggestions_router
from bot.adapters.http.endpoints.v1.bot.curation import router as curation_router
from bot.adapters.http.endpoints.v1.bot.dlq import router as dlq_router
from bot.adapters.http.endpoints.v1.bot.flags import router as flags_router
from bot.adapters.http.endpoints.v1.bot.health import router as health_router
from bot.adapters.http.endpoints.v1.bot.platforms import router as platforms_router
from bot.adapters.http.endpoints.v1.bot.whatsapp import router as whatsapp_router
from bot.adapters.http.endpoints.v1.group.blocks import router as blocks_router
from bot.adapters.http.endpoints.v1.group.chats import router as chats_router
from bot.adapters.http.endpoints.v1.group.config import router as config_router
from bot.adapters.http.endpoints.v1.staff.audit import router as audit_router
from bot.adapters.http.endpoints.v1.staff.auth import router as auth_router
from bot.adapters.http.endpoints.v1.staff.devs import router as devs_router
from bot.adapters.http.endpoints.v1.staff.owner import router as owner_router
from bot.adapters.http.endpoints.v1.staff.staff import router as staff_router
from bot.adapters.http.endpoints.v1.usage.command_health import router as command_health_router
from bot.adapters.http.endpoints.v1.usage.stats import router as stats_router
from bot.adapters.http.endpoints.v1.usage.traffic import router as traffic_router
from bot.adapters.http.endpoints.v1.usage.usage import router as usage_router
from bot.adapters.http.endpoints.v1.web_chat import router as web_chat_router
from bot.adapters.telegram.bot import TelegramBot
from bot.adapters.whatsapp.announcements import WhatsAppAnnouncements
from bot.adapters.whatsapp.broker_client import BrokerWhatsAppClient
from bot.adapters.whatsapp.groups import groups as whatsapp_groups
from bot.adapters.whatsapp.member_standing import group_name as whatsapp_group_name
from bot.adapters.whatsapp.member_standing import other_id as whatsapp_other_id
from bot.adapters.whatsapp.member_standing import standing as whatsapp_standing
from bot.application.agent.curation import Curation
from bot.application.agent.throttled_agent import ThrottledAgent
from bot.application.announcements.announcement_audience import AnnouncementAudience
from bot.application.announcements.announcement_pace import SteadyPace, WhatsAppPace
from bot.application.announcements.announcements import Announcements
from bot.application.announcements.announcer import AnnouncementRoute, Announcer
from bot.application.announcements.birthday_scheduler import BirthdayScheduler
from bot.application.chats.chat_directory import ChatDirectory
from bot.application.chats.member_groups import MemberGroups
from bot.application.chats.people import People
from bot.application.commands.bot_core import BotCore
from bot.application.commands.command_handler import CommandHandler
from bot.application.commands.switchable_commands import SwitchableCommands
from bot.application.commands.web_chat import WebChat
from bot.application.usage.health_log import HealthLog
from bot.application.usage.moment_log import MomentLog
from bot.application.usage.origins import Origins
from bot.application.usage.traffic_report import TrafficReport
from bot.application.usage.usage_copy import copy_hourly
from bot.application.usage.usage_counter import UsageCounter
from bot.application.usage.usage_report import UsageReport
from bot.application.usage.visit_log import VisitLog
from bot.composition.agent import example_index
from bot.composition.commands import register_all_commands, subscriber_store
from bot.composition.whatsapp import steal_group
from bot.domain.models.command.config import Platform
from bot.domain.services.group.group_welcome import GroupWelcomeService
from bot.domain.shared.command_registry import CommandRegistry
from bot.infrastructure.access.access_identity import AccessIdentity
from bot.infrastructure.access.login_links import LoginLinks
from bot.infrastructure.access.owner_tokens import OwnerTokens
from bot.infrastructure.access.session_tokens import SessionTokens
from bot.infrastructure.access.turnstile import Turnstile
from bot.infrastructure.access.visitor_limit import VisitorLimit
from bot.infrastructure.access.visitor_tokens import VisitorTokens
from bot.infrastructure.access.write_limit import WriteLimit
from bot.infrastructure.agent.agent_rate_limiter import AgentRateLimiter
from bot.infrastructure.agent.curation_store import SqlCurationStore
from bot.infrastructure.announcements.announcement_store import SqlAnnouncementStore
from bot.infrastructure.announcements.audience_store import SqlAudienceStore
from bot.infrastructure.announcements.delivery_store import SqlDeliveryStore
from bot.infrastructure.broker.broker import RabbitBroker
from bot.infrastructure.broker.command_inbox import RedisCommandInbox
from bot.infrastructure.broker.dead_letters import DeadLetters
from bot.infrastructure.database.chat_store import SqlChatStore
from bot.infrastructure.database.database import Database
from bot.infrastructure.database.schema_migrator import SchemaMigrator
from bot.infrastructure.mongo.birthday_store import BirthdayCalendar
from bot.infrastructure.mongo.mongodb import MongoDBConnection
from bot.infrastructure.observability.runtime_metrics import LoopLagMonitor
from bot.infrastructure.outside.media_links import MediaLinks
from bot.infrastructure.outside.media_spool import MediaSpool
from bot.infrastructure.platform.platform_supervisor import PlatformSupervisor, Shutdown
from bot.infrastructure.platform.whatsapp_link import WhatsAppLink
from bot.infrastructure.usage.cloudflare_analytics import CloudflareAnalytics
from bot.infrastructure.usage.moment_store import SqlMomentStore
from bot.infrastructure.usage.usage_store import SqlUsageStore
from bot.infrastructure.usage.visit_store import SqlVisitStore
from bot.ports.agent.agent_orchestrator_port import AgentOrchestratorPort
from bot.settings import Settings

logger = structlog.get_logger()
settings = Settings()


async def _connect_whatsapp(
    core: BotCore,
    people: People,
    chats: ChatDirectory,
    announcements: Announcements,
    media_links: MediaLinks | None = None,
) -> Shutdown:
    broker = RabbitBroker()
    try:
        await broker.connect(settings.rabbitmq_url)
        whatsapp = BrokerWhatsAppClient(broker)
        core.registry.set_whatsapp(whatsapp)
        people.whatsapp = whatsapp
        core.roles.register(
            Platform.WHATSAPP,
            partial(whatsapp_standing, whatsapp),
            partial(whatsapp_other_id, whatsapp),
        )
        core.group_names.register(Platform.WHATSAPP, partial(whatsapp_group_name, whatsapp))
        chats.register(Platform.WHATSAPP, partial(whatsapp_groups, whatsapp), whatsapp.group_leave)
        handler = CommandHandler(core.registry, _throttled(core.agent), core.config)
        await CommandConsumer(
            broker, handler, core.executions, inbox=_inbox(), media_links=media_links
        ).start()
        await GroupEventConsumer(
            broker, steal_group(whatsapp, settings), GroupWelcomeService(whatsapp), chats
        ).start()
        if link := _whatsapp_link():
            await SessionEventConsumer(broker, link).start()
        # Last, so nothing leaves through a broker that didn't finish starting.
        announcements.register(Platform.WHATSAPP, _whatsapp_route(whatsapp, media_links))
    except BaseException:
        # Close the half-open connections before the supervisor retries with a fresh broker.
        await broker.close()
        raise
    birthdays = asyncio.create_task(BirthdayScheduler(whatsapp, _redis(), BirthdayCalendar()).run())
    return partial(_stop_whatsapp, broker, birthdays)


def _whatsapp_route(
    whatsapp: BrokerWhatsAppClient, media_links: MediaLinks | None
) -> AnnouncementRoute:
    link = _whatsapp_link()
    sender = WhatsAppAnnouncements(whatsapp, media_links, settings.resenhazord2_jid)
    return AnnouncementRoute(
        sender.to_group,
        sender.to_person,
        sender.retract,
        WhatsAppPace(
            partial(SqlDeliveryStore().tried_since, Platform.WHATSAPP), link.read if link else None
        ),
    )


async def _stop_whatsapp(broker: RabbitBroker, birthdays: asyncio.Task[None]) -> None:
    birthdays.cancel()
    await asyncio.gather(birthdays, return_exceptions=True)
    await broker.close()


def _media_spool() -> MediaSpool:
    # Discord and Telegram upload from it whether or not WhatsApp links to it.
    if settings.media_spool_dir:
        return MediaSpool(Path(settings.media_spool_dir))
    return MediaSpool.private_default()


def _media_links(spool: Path) -> MediaLinks | None:
    if not settings.media_base_url:
        return None
    if not settings.media_by_reference:
        logger.error('media_links_disabled', reason='MEDIA_URL_SECRET is too short')
        return None
    return MediaLinks(
        base_url=settings.media_base_url.rstrip('/'),
        secret=settings.media_url_secret.encode(),
        spool=spool,
    )


def _member_auth(core: BotCore) -> MemberAuth | None:
    redis = _redis()
    if redis is None or not settings.jwt_secret or not settings.web_origin:
        return None
    secret = settings.jwt_secret.encode()
    if len(secret) < settings.MIN_JWT_SECRET_BYTES:
        logger.error('member_auth_disabled', reason='JWT_SECRET is too short')
        return None
    return MemberAuth(
        SessionTokens(secret),
        LoginLinks(redis),
        WriteLimit(redis),
        core.roles,
        MemberGroups(SqlChatStore().names, core.roles, core.group_names, core.config),
        settings.web_origin,
    )


def _web_chat(core: BotCore) -> WebChatAccess | None:
    redis = _redis()
    if redis is None or not settings.web_chat_ready:
        return None
    return WebChatAccess(
        WebChat(core.registry, core.config.switches),
        Turnstile(settings.turnstile_site_key, settings.turnstile_secret),
        VisitorTokens(settings.jwt_secret.encode()),
        VisitorLimit(redis),
        VisitLog(redis, SqlVisitStore()),
        settings.web_origin,
    )


def _owner_auth() -> OwnerAuth | None:
    if not settings.owner_ready:
        return None
    emails = (email.strip().casefold() for email in settings.owner_emails.split(','))
    return OwnerAuth(
        AccessIdentity.of_team(settings.cf_access_team_domain, settings.cf_access_aud),
        OwnerTokens(settings.jwt_secret.encode()),
        frozenset(filter(None, emails)),
        settings.web_origin,
    )


def _owner_contact() -> str | None:
    jids = (jid.strip() for jid in settings.owner_jids.split(','))
    return next(filter(None, jids), None)


def _traffic_report() -> TrafficReport | None:
    token = settings.cloudflare_analytics_token
    ids = (settings.cloudflare_account_id, settings.cloudflare_zone_id)
    redis = _redis()
    if redis is None or not token or not all(ids):
        return None
    site = urlsplit(settings.web_origin).hostname or ''
    return TrafficReport(CloudflareAnalytics(*ids, site, token), redis)


def _whatsapp_link() -> WhatsAppLink | None:
    redis = _redis()
    return WhatsAppLink(redis, settings.rabbitmq_url) if redis else None


def _usage_copies(
    registry: CommandRegistry, people: People, web_chat: WebChatAccess | None
) -> list[Callable[[], Awaitable[None]]]:
    """Start counting what runs. Each count is copied to Postgres every hour."""
    redis = _redis()
    if redis is None:
        return []
    usage = UsageCounter(redis, SqlUsageStore())
    registry.on_success(usage.record)
    moments = MomentLog(redis, SqlMomentStore(), Origins(people))
    registry.on_end(moments.record)
    return [usage.copy, moments.copy, *([web_chat.visits.copy] if web_chat else [])]


def _health_log(registry: CommandRegistry) -> HealthLog | None:
    redis = _redis()
    if redis is None:
        return None
    log = HealthLog(redis)
    registry.on_end(lambda config, _, failure: log.record(config.name, failure))
    return log


def _usage_report(registry: CommandRegistry) -> UsageReport | None:
    redis = _redis()
    return UsageReport(SqlUsageStore(), registry, redis) if redis else None


async def _sweep_media(spool: MediaSpool) -> None:
    while True:
        await asyncio.to_thread(spool.sweep)
        await asyncio.sleep(spool.SWEEP_SECONDS)


def _throttled(agent: AgentOrchestratorPort) -> ThrottledAgent:
    limiter = AgentRateLimiter.from_url(settings.redis_url) if settings.redis_url else None
    return ThrottledAgent(agent, limiter)


def _inbox() -> RedisCommandInbox | None:
    return RedisCommandInbox.from_url(settings.redis_url) if settings.redis_url else None


def _redis() -> Redis | None:
    return Redis.from_url(settings.redis_url) if settings.redis_url else None


async def _connect_telegram(
    core: BotCore, chats: ChatDirectory, announcements: Announcements
) -> Shutdown:
    # A fresh bot per attempt: a half-initialized one would re-register its handlers.
    telegram_bot = TelegramBot(settings.telegram_token, settings.telegram_bot_username, core, chats)
    await telegram_bot.start()
    core.roles.register(Platform.TELEGRAM, telegram_bot.standing)
    core.group_names.register(Platform.TELEGRAM, telegram_bot.group_name)
    chats.register(Platform.TELEGRAM, telegram_bot.groups, telegram_bot.leave)
    sender = telegram_bot.announcements()
    announcements.register(
        Platform.TELEGRAM,
        AnnouncementRoute(sender.send, sender.send, sender.retract, SteadyPace()),
    )
    return telegram_bot.stop


async def _connect_discord(
    core: BotCore, chats: ChatDirectory, announcements: Announcements
) -> Shutdown:
    discord_bot = DiscordBot(settings.discord_server_guild_id, core, chats)
    discord_bot.register_commands()
    await discord_bot.start(settings.discord_token)
    core.roles.register(Platform.DISCORD, discord_bot.standing)
    core.group_names.register(Platform.DISCORD, discord_bot.group_name)
    chats.register(Platform.DISCORD, discord_bot.channels, discord_bot.leave)
    sender = discord_bot.announcements()
    announcements.register(
        Platform.DISCORD,
        AnnouncementRoute(sender.to_group, sender.to_person, sender.retract, SteadyPace()),
        sender.servers,
    )
    return discord_bot.stop


def _announcements() -> Announcements:
    subscribers = subscriber_store(settings)
    return Announcements(
        SqlAnnouncementStore(),
        AnnouncementAudience(SqlAudienceStore(), subscribers),
        Announcer(SqlAnnouncementStore(), SqlDeliveryStore(subscribers)),
    )


@asynccontextmanager
async def lifespan(fastapi_app: FastAPI) -> AsyncIterator[None]:
    spool = _media_spool()
    media_links = _media_links(spool.path)
    fastapi_app.state.media_links = media_links
    fastapi_app.state.owner_auth = _owner_auth()
    fastapi_app.state.traffic_report = _traffic_report()
    core = register_all_commands(media_spool=spool.path)
    fastapi_app.state.member_auth = _member_auth(core)
    fastapi_app.state.web_chat = _web_chat(core)
    fastapi_app.state.chat_settings = core.chat_settings
    fastapi_app.state.group_names = core.group_names
    fastapi_app.state.chats = chats = ChatDirectory(SqlChatStore())
    announcements = _announcements()
    fastapi_app.state.announcements = announcements
    fastapi_app.state.owner_contact = _owner_contact()
    people = People()
    fastapi_app.state.people = people
    await SchemaMigrator.upgrade(Database.engine())
    switches = core.config.switches
    fastapi_app.state.switches = switches
    fastapi_app.state.switchable_commands = SwitchableCommands(core.registry)
    # Loaded before the first command can arrive.
    await switches.reload()
    copies = _usage_copies(core.registry, people, fastapi_app.state.web_chat)
    fastapi_app.state.health_log = _health_log(core.registry)
    fastapi_app.state.usage_report = _usage_report(core.registry)
    curation = Curation(SqlCurationStore(), core.registry, example_index(settings))
    fastapi_app.state.curation = curation
    platforms = PlatformSupervisor()
    fastapi_app.state.platforms = platforms
    if settings.rabbitmq_url:
        fastapi_app.state.dead_letters = DeadLetters(settings.rabbitmq_url)
        fastapi_app.state.whatsapp_link = _whatsapp_link()
        # Broker outages heal on their own, so WhatsApp never gives up retrying.
        platforms.start(
            Platform.WHATSAPP,
            partial(_connect_whatsapp, core, people, chats, announcements, media_links),
        )
    if settings.discord_token and settings.discord_server_guild_id:
        platforms.start(Platform.DISCORD, partial(_connect_discord, core, chats, announcements))
    if settings.telegram_token:
        platforms.start(Platform.TELEGRAM, partial(_connect_telegram, core, chats, announcements))
    background = [
        asyncio.create_task(LoopLagMonitor(metrics.get_meter(__name__)).run()),
        asyncio.create_task(_sweep_media(spool)),
        asyncio.create_task(curation.run()),
        asyncio.create_task(switches.run()),
        asyncio.create_task(chats.run()),
        asyncio.create_task(announcements.announcer.run()),
        asyncio.create_task(announcements.run()),
        asyncio.create_task(copy_hourly(*copies)),
    ]
    logger.info('app_started')
    yield
    for task in background:
        task.cancel()
    await asyncio.gather(*background, return_exceptions=True)
    try:
        await platforms.stop()
    finally:
        await MongoDBConnection.close()
        await Database.close()
    logger.info('app_stopped')


def allow_panel(fastapi_app: FastAPI, origin: str) -> None:
    # The panel lives on another host and sends its cookie, so the browser asks first.
    if origin:
        fastapi_app.add_middleware(
            CORSMiddleware,
            allow_origins=[origin],
            allow_credentials=True,
            allow_methods=['GET', 'POST', 'PUT', 'DELETE'],
            allow_headers=['Content-Type'],
            expose_headers=['Retry-After'],
        )


app = FastAPI(title='Resenhazord2 Python Core', lifespan=lifespan)
app.include_router(health_router)
app.include_router(platforms_router)
app.include_router(traffic_router)
app.include_router(dlq_router)
app.include_router(whatsapp_router)
app.include_router(media_router)
allow_panel(app, settings.web_origin)
app.include_router(auth_router)
app.include_router(config_router)
app.include_router(owner_router)
app.include_router(staff_router)
app.include_router(stats_router)
app.include_router(web_chat_router)
app.include_router(usage_router)
app.include_router(suggestions_router)
app.include_router(curation_router)
app.include_router(audit_router)
app.include_router(flags_router)
app.include_router(blocks_router)
app.include_router(devs_router)
app.include_router(command_health_router)
app.include_router(chats_router)
app.include_router(announcements_router)
