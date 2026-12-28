import asyncio
from functools import partial

from bot.adapters.broker.command_consumer import CommandConsumer
from bot.adapters.broker.group_event_consumer import GroupEventConsumer
from bot.adapters.broker.session_event_consumer import SessionEventConsumer
from bot.adapters.whatsapp.announcements import WhatsAppAnnouncements
from bot.adapters.whatsapp.broker_client import broker_whatsapp
from bot.adapters.whatsapp.groups import groups as whatsapp_groups
from bot.adapters.whatsapp.member_standing import group_name as whatsapp_group_name
from bot.adapters.whatsapp.member_standing import other_id as whatsapp_other_id
from bot.adapters.whatsapp.member_standing import standing as whatsapp_standing
from bot.application.agent.throttled_agent import ThrottledAgent
from bot.application.announcements.announcement_pace import WhatsAppPace
from bot.application.announcements.announcement_route import AnnouncementRoute
from bot.application.announcements.birthday_scheduler import BirthdayScheduler
from bot.application.commands.command_handler import CommandHandler
from bot.composition.runtime import Runtime, redis_client
from bot.domain.models.command.config import Platform
from bot.domain.services.group.group_welcome import GroupWelcomeService
from bot.domain.services.group.steal_group import StealGroupService
from bot.infrastructure.agent.agent_rate_limiter import AgentRateLimiter
from bot.infrastructure.announcements.delivery_log import SqlDeliveryLog
from bot.infrastructure.broker.broker import RabbitBroker
from bot.infrastructure.broker.command_inbox import RedisCommandInbox
from bot.infrastructure.mongo.birthday_store import BirthdayCalendar
from bot.infrastructure.mongo.dev_list_store import MongoDevCheck
from bot.infrastructure.mongo.idempotent_counter import IdempotentCounter
from bot.infrastructure.outside.http_client import HttpClient
from bot.infrastructure.outside.media_links import MediaLinks
from bot.infrastructure.platform.platform_supervisor import Shutdown
from bot.infrastructure.platform.whatsapp_link import WhatsAppLink
from bot.ports.agent.agent_orchestrator_port import AgentOrchestratorPort
from bot.ports.platform.whatsapp_port import WhatsAppPort
from bot.settings import Settings


async def connect_whatsapp(settings: Settings, runtime: Runtime) -> Shutdown:
    core, chats, media_links = runtime.core, runtime.chats, runtime.media_links
    broker = RabbitBroker()
    try:
        await broker.connect(settings.rabbitmq_url)
        whatsapp = broker_whatsapp(broker.messages, broker.rpc)
        for command in core.registry.commands:
            command.whatsapp = whatsapp
        runtime.people.whatsapp = whatsapp
        core.roles.register(
            Platform.WHATSAPP,
            partial(whatsapp_standing, whatsapp),
            partial(whatsapp_other_id, whatsapp),
        )
        core.group_names.register(Platform.WHATSAPP, partial(whatsapp_group_name, whatsapp))
        chats.register(
            Platform.WHATSAPP, partial(whatsapp_groups, whatsapp), whatsapp.actions.group_leave
        )
        handler = CommandHandler(
            core.registry, _throttled(settings, core.agent), core.config, MongoDevCheck()
        )
        await CommandConsumer(
            broker.messages,
            handler,
            core.executions,
            inbox=_inbox(settings),
            media_links=media_links,
        ).start()
        await GroupEventConsumer(
            broker.messages, steal_group(whatsapp, settings), GroupWelcomeService(whatsapp), chats
        ).start()
        if link := whatsapp_link(settings):
            await SessionEventConsumer(broker.messages, link).start()
        # Last, so nothing leaves through a broker that didn't finish starting.
        runtime.announcements.register(Platform.WHATSAPP, _route(settings, whatsapp, media_links))
    except BaseException:
        # Close the half-open connections before the supervisor retries with a fresh broker.
        await broker.close()
        raise
    birthdays = asyncio.create_task(
        BirthdayScheduler(whatsapp, redis_client(settings), BirthdayCalendar()).run()
    )
    return partial(_stop, broker, birthdays)


def whatsapp_link(settings: Settings) -> WhatsAppLink | None:
    redis = redis_client(settings)
    return WhatsAppLink(redis, settings.rabbitmq_url) if redis else None


def steal_group(whatsapp: WhatsAppPort, settings: Settings) -> StealGroupService:
    return StealGroupService(
        HttpClient(),
        whatsapp,
        IdempotentCounter('colonias', 'number'),
        bot_jid=settings.resenhazord2_jid,
        resenha_jid=settings.resenha_jid,
    )


def _route(
    settings: Settings, whatsapp: WhatsAppPort, media_links: MediaLinks | None
) -> AnnouncementRoute:
    link = whatsapp_link(settings)
    sender = WhatsAppAnnouncements(whatsapp, media_links, settings.resenhazord2_jid)
    return AnnouncementRoute(
        sender.to_group,
        sender.to_person,
        sender.retract,
        WhatsAppPace(
            partial(SqlDeliveryLog().tried_since, Platform.WHATSAPP), link.read if link else None
        ),
    )


async def _stop(broker: RabbitBroker, birthdays: asyncio.Task[None]) -> None:
    birthdays.cancel()
    await asyncio.gather(birthdays, return_exceptions=True)
    await broker.close()


def _throttled(settings: Settings, agent: AgentOrchestratorPort) -> ThrottledAgent:
    limiter = AgentRateLimiter.from_url(settings.redis_url) if settings.redis_url else None
    return ThrottledAgent(agent, limiter)


def _inbox(settings: Settings) -> RedisCommandInbox | None:
    return RedisCommandInbox.from_url(settings.redis_url) if settings.redis_url else None
