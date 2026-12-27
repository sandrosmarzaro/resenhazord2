"""Finds every command under bot/domain/commands and wires the core around them."""

import inspect
from collections.abc import Iterator
from contextlib import suppress
from importlib import import_module
from pathlib import Path

from redis.asyncio import Redis

from bot.application.bot_core import BotCore
from bot.application.bot_switches import BotSwitches
from bot.application.chat_settings import ChatSettings
from bot.application.command_registry import CommandRegistry
from bot.application.config_service import ConfigService
from bot.application.group_names import GroupNames
from bot.application.live_roles import LiveRoles
from bot.application.togglable_commands import TogglableCommands
from bot.composition.agent import build_agent_graph, curation_capture
from bot.composition.container import Container, UnavailableError
from bot.domain.commands.base import Command
from bot.domain.services.discord import DiscordService
from bot.domain.services.group_admin import GroupAdminService
from bot.infrastructure.cached_config_store import CachedConfigStore
from bot.infrastructure.child_process import run_process
from bot.infrastructure.config_store import SqlConfigStore
from bot.infrastructure.contact_cipher import ContactCipher
from bot.infrastructure.database import Database
from bot.infrastructure.execution_store import ExecutionStore
from bot.infrastructure.github_issues import GitHubIssues
from bot.infrastructure.http_client import HttpClient
from bot.infrastructure.issue_filings import IssueFilings
from bot.infrastructure.login_links import LoginLinks
from bot.infrastructure.mongodb import MongoDBConnection
from bot.infrastructure.subscriber_store import SqlSubscriberStore
from bot.infrastructure.switch_store import SqlSwitchStore
from bot.ports.outside.download_port import DownloadPort
from bot.ports.outside.http_port import HttpPort
from bot.ports.outside.process_port import ProcessPort
from bot.ports.storage.config_store_port import ConfigStorePort
from bot.settings import Settings


def register_all_commands(
    settings: Settings | None = None, media_spool: Path | None = None
) -> BotCore:
    settings = settings or Settings()
    MongoDBConnection.configure(settings.mongodb_uri, settings.mongodb_db_name)
    Database.configure(settings.database_url)
    executions = ExecutionStore(_redis(settings))
    config_store = CachedConfigStore(SqlConfigStore())
    registry = CommandRegistry()
    instances = {
        CommandRegistry: registry,
        ConfigStorePort: config_store,
        ExecutionStore: executions,
    }
    container = Container(instances | _adapters(settings), _values(settings, media_spool))
    for command in command_classes():
        with suppress(UnavailableError):
            registry.register(container.build(command))

    # After commands are registered, so the mapper sees the full tool set.
    agent = build_agent_graph(
        registry, settings, settings.redis_url, capture=curation_capture(settings)
    )
    return BotCore(
        agent,
        executions,
        ConfigService(config_store, BotSwitches(SqlSwitchStore(), _redis(settings))),
        registry,
        LiveRoles(GroupAdminService(config_store)),
        ChatSettings(config_store, TogglableCommands(registry)),
        GroupNames(),
    )


def command_classes() -> Iterator[type[Command]]:
    package = Command.__module__.removesuffix('.base')
    root = Path(inspect.getfile(Command)).parent
    for path in sorted(root.rglob('*.py')):
        module = path.relative_to(root).with_suffix('').as_posix().replace('/', '.')
        name = f'{package}.{module}'
        for _, member in inspect.getmembers(import_module(name), inspect.isclass):
            defined_here = member.__module__ == name
            if defined_here and issubclass(member, Command) and not inspect.isabstract(member):
                yield member


def subscriber_store(settings: Settings) -> SqlSubscriberStore | None:
    cipher = ContactCipher.from_keys(settings.contact_encryption_key, settings.contact_hash_key)
    return SqlSubscriberStore(cipher) if cipher else None


# None turns off a command that needs it, or the part of the command that does.
def _adapters(settings: Settings) -> dict[type, object]:
    redis, http = _redis(settings), HttpClient()
    drive = settings.discord_token and settings.discord_drive_guild_id
    token = settings.github_issues_token
    return {
        HttpPort: http,
        DownloadPort: http,
        ProcessPort: run_process,
        DiscordService: DiscordService(
            http, settings.discord_token, settings.discord_drive_guild_id
        )
        if drive
        else None,
        GitHubIssues: GitHubIssues(token, settings.github_repository) if token else None,
        IssueFilings: IssueFilings(redis),
        LoginLinks: LoginLinks(redis) if redis and settings.panel_ready else None,
        SqlSubscriberStore: subscriber_store(settings),
    }


def _values(settings: Settings, media_spool: Path | None) -> dict[str, object]:
    return settings.model_dump() | {
        'bot_jid': settings.resenhazord2_jid,
        'cookies_path': settings.ytdlp_cookies,
        'spool': media_spool,
    }


def _redis(settings: Settings) -> Redis | None:
    return Redis.from_url(settings.redis_url) if settings.redis_url else None
