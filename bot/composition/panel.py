"""Builds who may enter each side of the panel, or None while its settings are missing."""

from urllib.parse import urlsplit

import structlog

from bot.adapters.http.auth.member_auth import MemberAuth
from bot.adapters.http.auth.owner_auth import OwnerAuth
from bot.adapters.http.auth.web_chat_access import WebChatAccess
from bot.application.chats.member_groups import MemberGroups
from bot.application.commands.bot_core import BotCore
from bot.application.commands.web_chat import WebChat
from bot.application.usage.traffic_report import TrafficReport
from bot.application.usage.visit_log import VisitLog
from bot.composition.runtime import redis_client
from bot.infrastructure.access.access_identity import AccessIdentity
from bot.infrastructure.access.login_links import LoginLinks
from bot.infrastructure.access.owner_tokens import OwnerTokens
from bot.infrastructure.access.session_tokens import SessionTokens
from bot.infrastructure.access.turnstile import Turnstile
from bot.infrastructure.access.visitor_limit import VisitorLimit
from bot.infrastructure.access.visitor_tokens import VisitorTokens
from bot.infrastructure.access.write_limit import WriteLimit
from bot.infrastructure.database.chat_store import SqlChatStore
from bot.infrastructure.outside.http_downloads import HttpDownloads
from bot.infrastructure.usage.cloudflare_analytics import CloudflareAnalytics
from bot.infrastructure.usage.pending_tally import PendingTally
from bot.infrastructure.usage.visit_store import SqlVisitStore
from bot.settings import Settings

logger = structlog.get_logger()


def member_auth(settings: Settings, core: BotCore) -> MemberAuth | None:
    redis = redis_client(settings)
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


def web_chat(settings: Settings, core: BotCore) -> WebChatAccess | None:
    redis = redis_client(settings)
    if redis is None or not settings.web_chat_ready:
        return None
    return WebChatAccess(
        WebChat(core.registry, core.config.switches, HttpDownloads.get_capped),
        Turnstile(settings.turnstile_site_key, settings.turnstile_secret),
        VisitorTokens(settings.jwt_secret.encode()),
        VisitorLimit(redis),
        VisitLog(PendingTally(redis, 'visits'), SqlVisitStore()),
        settings.web_origin,
    )


def owner_auth(settings: Settings) -> OwnerAuth | None:
    if not settings.owner_ready:
        return None
    emails = (email.strip().casefold() for email in settings.owner_emails.split(','))
    return OwnerAuth(
        AccessIdentity.of_team(settings.cf_access_team_domain, settings.cf_access_aud),
        OwnerTokens(settings.jwt_secret.encode()),
        frozenset(filter(None, emails)),
        settings.web_origin,
    )


def owner_contact(settings: Settings) -> str | None:
    jids = (jid.strip() for jid in settings.owner_jids.split(','))
    return next(filter(None, jids), None)


def traffic_report(settings: Settings) -> TrafficReport | None:
    token = settings.cloudflare_analytics_token
    ids = (settings.cloudflare_account_id, settings.cloudflare_zone_id)
    redis = redis_client(settings)
    if redis is None or not token or not all(ids):
        return None
    site = urlsplit(settings.web_origin).hostname or ''
    return TrafficReport(CloudflareAnalytics(*ids, site, token), redis)
