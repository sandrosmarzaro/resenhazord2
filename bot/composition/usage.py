from collections.abc import Awaitable, Callable
from functools import partial

from upstash_vector import AsyncIndex

from bot.adapters.http.auth.web_chat_access import WebChatAccess
from bot.application.chats.people import People
from bot.application.usage.health_log import HealthLog
from bot.application.usage.moment_log import MomentLog
from bot.application.usage.origins import Origins
from bot.application.usage.usage_counter import UsageCounter
from bot.application.usage.usage_report import UsageReport
from bot.composition.runtime import redis_client
from bot.domain.shared.command_registry import CommandRegistry
from bot.infrastructure.observability.database_sizes import (
    SizeReader,
    mongo_size,
    redis_size,
    vector_size,
)
from bot.infrastructure.usage.moment_store import SqlMomentStore
from bot.infrastructure.usage.pending_tally import PendingTally
from bot.infrastructure.usage.usage_store import SqlUsageStore
from bot.settings import Settings


def usage_copies(
    settings: Settings, registry: CommandRegistry, people: People, web_chat: WebChatAccess | None
) -> list[Callable[[], Awaitable[None]]]:
    """Start counting what runs. Each count is copied to Postgres every hour."""
    redis = redis_client(settings)
    if redis is None:
        return []
    usage = UsageCounter(redis, PendingTally(redis, 'usage'), SqlUsageStore())
    moments = MomentLog(redis, PendingTally(redis, 'moments'), SqlMomentStore(), Origins(people))
    for command in registry.commands:
        command.on_success = usage.record
        command.on_end.append(moments.record)
    return [usage.copy, moments.copy, *([web_chat.visits.copy] if web_chat else [])]


def health_log(settings: Settings, registry: CommandRegistry) -> HealthLog | None:
    redis = redis_client(settings)
    if redis is None:
        return None
    log = HealthLog(redis)
    for command in registry.commands:
        command.on_end.append(lambda config, _, failure: log.record(config.name, failure))
    return log


def usage_report(settings: Settings, registry: CommandRegistry) -> UsageReport | None:
    redis = redis_client(settings)
    if redis is None:
        return None
    return UsageReport(SqlUsageStore(), SqlMomentStore().ranking, registry, redis)


def size_readers(settings: Settings) -> dict[str, SizeReader]:
    readers: dict[str, SizeReader] = {'mongodb': mongo_size}
    if redis := redis_client(settings):
        readers['redis'] = partial(redis_size, redis)
    if url := settings.upstash_vector_rest_url:
        index = AsyncIndex(url=url, token=settings.upstash_vector_rest_token)
        readers['upstash_vector'] = partial(vector_size, index)
    return readers
