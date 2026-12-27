"""Finds every command under bot/domain/commands and wires the core around them."""

import inspect
from collections.abc import Iterator
from contextlib import suppress
from importlib import import_module
from pathlib import Path

from bot.application.chats.chat_settings import ChatSettings
from bot.application.chats.config_service import ConfigService
from bot.application.chats.group_names import GroupNames
from bot.application.chats.live_roles import LiveRoles
from bot.application.commands.bot_core import BotCore
from bot.application.commands.bot_switches import BotSwitches
from bot.composition.agent import build_agent_graph, curation_capture
from bot.composition.container import Container, UnavailableError
from bot.composition.redis_client import redis_client
from bot.domain.commands.base import Command
from bot.domain.services.config.togglable_commands import TogglableCommands
from bot.domain.services.group.group_admin import GroupAdminService
from bot.domain.services.outside.discord import DiscordService
from bot.domain.shared.command_registry import CommandRegistry
from bot.infrastructure.access.login_links import LoginLinks
from bot.infrastructure.announcements.contact_cipher import ContactCipher
from bot.infrastructure.announcements.subscriber_store import SqlSubscriberStore
from bot.infrastructure.bug_report.execution_store import ExecutionStore
from bot.infrastructure.bug_report.github_issues import GitHubIssues
from bot.infrastructure.bug_report.issue_filings import IssueFilings
from bot.infrastructure.database.cached_config_store import CachedConfigStore
from bot.infrastructure.database.config_store import SqlConfigStore
from bot.infrastructure.database.database import Database
from bot.infrastructure.database.switch_store import SqlSwitchStore
from bot.infrastructure.mongo.birthday_store import BirthdayBook, BirthdayCalendar
from bot.infrastructure.mongo.dev_list_store import MongoDevList
from bot.infrastructure.mongo.idempotent_counter import IdempotentCounter
from bot.infrastructure.mongo.mention_list_store import (
    MentionListEditor,
    MentionListStore,
    MentionNicknameStore,
)
from bot.infrastructure.mongo.mongodb import MongoDBConnection
from bot.infrastructure.outside.child_process import run_process
from bot.infrastructure.outside.http_client import HttpClient
from bot.ports.outside.download_port import DownloadPort
from bot.ports.outside.http_port import HttpPort
from bot.ports.outside.issue_tracker_port import IssueTrackerPort
from bot.ports.outside.process_port import ProcessPort
from bot.ports.storage.birthdays_port import BirthdayBookPort, BirthdayCalendarPort
from bot.ports.storage.bug_report_ports import ExecutionsPort, IssueFilingsPort
from bot.ports.storage.config_store_port import ConfigStorePort
from bot.ports.storage.dev_list_port import DevCheckPort, DevListPort
from bot.ports.storage.login_links_port import LoginLinksPort
from bot.ports.storage.mention_lists_port import (
    MentionListEditsPort,
    MentionListsPort,
    MentionNicknamesPort,
)
from bot.ports.storage.subscribers_port import SubscribersPort
from bot.settings import Settings


def register_all_commands(
    settings: Settings | None = None, media_spool: Path | None = None
) -> BotCore:
    settings = settings or Settings()
    MongoDBConnection.configure(settings.mongodb_uri, settings.mongodb_db_name)
    Database.configure(settings.database_url)
    executions = ExecutionStore(redis_client(settings))
    config_store = CachedConfigStore(SqlConfigStore())
    registry = CommandRegistry()
    instances = {
        CommandRegistry: registry,
        ConfigStorePort: config_store,
        ExecutionsPort: executions,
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
        ConfigService(config_store, BotSwitches(SqlSwitchStore(), redis_client(settings))),
        registry,
        LiveRoles(GroupAdminService(config_store, MongoDevList())),
        ChatSettings(config_store, TogglableCommands(registry)),
        GroupNames(),
    )


def command_classes() -> Iterator[type[Command]]:
    package = Command.__module__.removesuffix('.base')
    root = Path(inspect.getfile(Command)).parent
    for path in sorted(root.rglob('*.py'), key=lambda path: path.name):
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
    redis, http = redis_client(settings), HttpClient()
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
        IssueTrackerPort: GitHubIssues(token, settings.github_repository) if token else None,
        IssueFilingsPort: IssueFilings(redis),
        LoginLinksPort: LoginLinks(redis) if redis and settings.panel_ready else None,
        SubscribersPort: subscriber_store(settings),
        **mongo_stores(),
    }


def mongo_stores() -> dict[type, object]:
    devs = MongoDevList()
    return {
        BirthdayBookPort: BirthdayBook(),
        BirthdayCalendarPort: BirthdayCalendar(),
        DevCheckPort: devs,
        DevListPort: devs,
        MentionListEditsPort: MentionListEditor(),
        MentionListsPort: MentionListStore(),
        MentionNicknamesPort: MentionNicknameStore(),
    }


def _values(settings: Settings, media_spool: Path | None) -> dict[str, object]:
    return settings.model_dump() | {
        'bot_jid': settings.resenhazord2_jid,
        'cookies_path': settings.ytdlp_cookies,
        'spool': media_spool,
        'nargas_counter': IdempotentCounter('borges', 'nargas'),
    }
