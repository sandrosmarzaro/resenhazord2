"""OpenTelemetry -> Grafana Cloud (LGTM) initialization.

Guarded on the OTLP endpoint the way Sentry is guarded on its DSN: an empty
endpoint installs no providers, so every OTel call stays a no-op. Traces,
metrics, and logs share one OTLP/HTTP endpoint and auth header; the HTTP
exporter needs the per-signal path (`/v1/traces` etc.) spelled out when the
endpoint is passed explicitly rather than read from the environment.
"""

import copy
import logging
import re
from typing import TYPE_CHECKING, cast

import httpx
import structlog
from opentelemetry import metrics, trace
from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.aio_pika import AioPikaInstrumentor
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor, RequestInfo
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Span

from bot.infrastructure.bug_report.trail_capture import TrailSpanProcessor
from bot.infrastructure.observability.runtime_metrics import register_process_gauges
from bot.infrastructure.observability.self_time import SelfTimeProcessor
from bot.settings import Settings

if TYPE_CHECKING:
    from fastapi import FastAPI

logger = structlog.get_logger()

_NAMESPACE = 'resenhazord2'
_NODE = 'core'
_TELEGRAM_BOT_TOKEN = re.compile(r'/bot\d+:[\w-]+')


def init_otel(settings: Settings, app: 'FastAPI') -> None:
    endpoint = settings.otel_exporter_otlp_endpoint.rstrip('/')
    if not endpoint:
        return

    headers = _parse_headers(settings.otel_exporter_otlp_headers)
    resource = Resource.create(
        {
            'service.name': settings.otel_service_name,
            'service.namespace': _NAMESPACE,
            'deployment.environment': _NODE,
        }
    )

    meter_provider = _init_metrics(endpoint, headers, resource)
    _init_traces(endpoint, headers, resource, meter_provider)
    _init_logs(endpoint, headers, resource)
    _instrument(app)
    logger.info('otel_initialized', endpoint=endpoint, service=settings.otel_service_name)


def _instrument(app: 'FastAPI') -> None:
    # FastAPI is instrumented by instance (the app is already built at import time,
    # so the global patch would miss it); httpx and aio-pika patch their libraries
    # globally, covering the outbound API calls and the broker publish/consume path.
    FastAPIInstrumentor.instrument_app(app)
    HTTPXClientInstrumentor().instrument(  # type: ignore[union-attr]
        request_hook=_annotate_request, async_request_hook=_annotate_request_async
    )
    AioPikaInstrumentor().instrument()  # type: ignore[union-attr]


def _annotate_request(span: Span, request: RequestInfo) -> None:
    # The host is the upstream's name for spanmetrics: http.url is the full URL, one
    # series per query string, and the old semconv this instrumentation emits has no
    # server.address of its own.
    # The instrumentation also types the bare tuple httpx < 0.20 passed; httpx 0.20+
    # always hands it a URL.
    url = cast('httpx.URL', request.url)
    span.set_attribute('server.address', url.host)
    # The Telegram Bot API carries the bot token in the URL path, which the httpx
    # instrumentation records verbatim as http.url — readable by anyone on Grafana.
    redacted, count = _TELEGRAM_BOT_TOKEN.subn('/bot<redacted>', str(request.url))
    if count:
        span.set_attribute('http.url', redacted)


async def _annotate_request_async(span: Span, request: RequestInfo) -> None:
    _annotate_request(span, request)


def _init_traces(
    endpoint: str, headers: dict[str, str], resource: Resource, meter_provider: MeterProvider
) -> None:
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=f'{endpoint}/v1/traces', headers=headers)
    provider.add_span_processor(SelfTimeProcessor(meter_provider.get_meter(__name__)))
    provider.add_span_processor(TrailSpanProcessor())
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)


def _init_metrics(endpoint: str, headers: dict[str, str], resource: Resource) -> MeterProvider:
    exporter = OTLPMetricExporter(endpoint=f'{endpoint}/v1/metrics', headers=headers)
    reader = PeriodicExportingMetricReader(exporter)
    provider = MeterProvider(resource=resource, metric_readers=[reader])
    metrics.set_meter_provider(provider)
    register_process_gauges(provider.get_meter(__name__))
    return provider


def _init_logs(endpoint: str, headers: dict[str, str], resource: Resource) -> None:
    provider = LoggerProvider(resource=resource)
    exporter = OTLPLogExporter(endpoint=f'{endpoint}/v1/logs', headers=headers)
    provider.add_log_record_processor(BatchLogRecordProcessor(exporter))
    set_logger_provider(provider)
    # Bridge stdlib logging (where structlog emits) into the OTel logs pipeline, so
    # every log ships to Loki as a structured record with the active trace's id
    # attached — logs and traces cross-link in Grafana. Sentry stays untouched.
    handler = LoggingHandler(logger_provider=provider)
    handler.addFilter(_without_structlog_internals)
    logging.getLogger().addHandler(handler)


def _without_structlog_internals(record: logging.LogRecord) -> logging.LogRecord:
    # structlog leaves its logger and method name on the record for the console formatter.
    # The bridge would export them as attributes, and the logger is an object OTel can't
    # encode: it warned once per line, which printed and shipped a second log each time.
    # A copy, because the console handler shares the record.
    exported = copy.copy(record)
    for name in ('_logger', '_name'):
        vars(exported).pop(name, None)
    return exported


def _parse_headers(raw: str) -> dict[str, str]:
    # OTEL_EXPORTER_OTLP_HEADERS form: comma-separated `key=value` pairs, e.g.
    # `Authorization=Basic <base64>`. The value itself never contains '='.
    headers: dict[str, str] = {}
    for pair in raw.split(','):
        key, sep, value = pair.partition('=')
        if sep and key.strip():
            headers[key.strip()] = value.strip()
    return headers
