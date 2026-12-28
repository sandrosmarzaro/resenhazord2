"""How long each database takes to answer, and what fails, on the queries the bot makes anyway.

Nothing here asks a database for anything, so Neon still sleeps when nobody uses the bot.
All three write the histogram OpenTelemetry names, which the Redis client already knows.
"""

from time import perf_counter
from typing import Any

from opentelemetry import metrics
from opentelemetry.metrics import Histogram, Meter
from pymongo.monitoring import (
    CommandFailedEvent,
    CommandListener,
    CommandStartedEvent,
    CommandSucceededEvent,
)
from redis.observability import MetricGroup, OTelConfig, get_observability_instance
from sqlalchemy import Engine, event
from sqlalchemy.engine import Connection, ExceptionContext

BUCKETS_SECONDS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10)
_STARTED = 'statement_started_at'


def duration_histogram(meter: Meter) -> Histogram:
    return meter.create_histogram(
        'db.client.operation.duration',
        unit='s',
        description='Time a database took to answer',
        explicit_bucket_boundaries_advisory=BUCKETS_SECONDS,
    )


_duration = duration_histogram(metrics.get_meter(__name__))


def _record(system: str, operation: str, seconds: float, error: str | None = None) -> None:
    attributes = {'db.system': system, 'db.operation.name': operation.upper()}
    if error:
        attributes['error.type'] = error
    _duration.record(seconds, attributes)


def time_redis() -> None:
    """Turn on what every Redis client measures by itself, those of LangGraph included."""
    get_observability_instance().init(
        OTelConfig(metric_groups=[MetricGroup.COMMAND], buckets_operation_duration=BUCKETS_SECONDS)
    )


class MongoTimings(CommandListener):
    def started(self, event: CommandStartedEvent) -> None:
        """The two others carry the duration."""

    def succeeded(self, event: CommandSucceededEvent) -> None:
        _record('mongodb', event.command_name, _seconds(event))

    def failed(self, event: CommandFailedEvent) -> None:
        error = event.failure.get('codeName') or event.failure.get('errtype', 'Unknown')
        _record('mongodb', event.command_name, _seconds(event), str(error))


def _seconds(event: CommandSucceededEvent | CommandFailedEvent) -> float:
    return event.duration_micros / 1_000_000


def time_postgres(engine: Engine) -> None:
    event.listen(engine, 'do_connect', _connect)
    event.listen(engine, 'before_cursor_execute', _before)
    event.listen(engine, 'after_cursor_execute', _after)
    event.listen(engine, 'handle_error', _failed)


def _connect(dialect: Any, _entry: object, arguments: Any, options: Any) -> Any:
    # Apart from the statements, because here is where a sleeping Neon takes its time.
    started = perf_counter()
    try:
        connection = dialect.connect(*arguments, **options)
    except Exception as error:
        _record('postgresql', 'connect', perf_counter() - started, type(error).__name__)
        raise
    _record('postgresql', 'connect', perf_counter() - started)
    return connection


def _before(connection: Connection, *_: object) -> None:
    connection.info[_STARTED] = perf_counter()


def _after(connection: Connection, _cursor: object, statement: str, *_: object) -> None:
    _record('postgresql', _verb(statement), perf_counter() - connection.info.pop(_STARTED))


def _failed(context: ExceptionContext) -> None:
    # A failed connection has none, and a failed commit has no statement.
    if context.connection is None or context.statement is None:
        return
    started = context.connection.info.pop(_STARTED, None)
    if started is not None:
        error = type(context.original_exception).__name__
        _record('postgresql', _verb(context.statement), perf_counter() - started, error)


def _verb(statement: str) -> str:
    return statement.split(maxsplit=1)[0]
