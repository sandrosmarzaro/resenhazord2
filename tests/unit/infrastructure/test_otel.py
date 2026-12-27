import logging

import httpx
import pytest
import structlog
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk._logs.export import InMemoryLogRecordExporter
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from bot.infrastructure.bug_report.command_trail import CommandTrail
from bot.infrastructure.bug_report.execution_store import ExecutionStore
from bot.infrastructure.observability.logging import configure_logging
from bot.infrastructure.observability.otel import _parse_headers, init_otel
from bot.settings import Settings
from tests.factories.command_data import GroupCommandDataFactory


def _metric_names(reader: InMemoryMetricReader) -> set[str]:
    data = reader.get_metrics_data()
    return {
        metric.name
        for resource in data.resource_metrics
        for scope in resource.scope_metrics
        for metric in scope.metrics
    }


@pytest.fixture
def otel_globals(mocker):
    return {
        name: mocker.patch(f'bot.infrastructure.observability.otel.{name}')
        for name in (
            'trace.set_tracer_provider',
            'metrics.set_meter_provider',
            'set_logger_provider',
            'FastAPIInstrumentor',
            'HTTPXClientInstrumentor',
            'AioPikaInstrumentor',
            'LoggingHandler',
            'OTLPSpanExporter',
            'OTLPMetricExporter',
            'OTLPLogExporter',
            'logging.getLogger',
        )
    }


@pytest.fixture
def otel_settings():
    return Settings(
        otel_exporter_otlp_endpoint='https://otlp.example/otlp',
        otel_exporter_otlp_headers='Authorization=Basic abc',
    )


class TestParseHeaders:
    def test_parses_authorization_basic_pair(self):
        headers = _parse_headers('Authorization=Basic dXNlcjpwYXNz')

        assert headers == {'Authorization': 'Basic dXNlcjpwYXNz'}

    def test_keeps_base64_padding_in_value(self):
        headers = _parse_headers('Authorization=Basic YWJjOjEyMw==')

        assert headers['Authorization'] == 'Basic YWJjOjEyMw=='

    def test_parses_multiple_comma_separated_pairs(self):
        headers = _parse_headers('Authorization=Basic abc,X-Scope-OrgID=1831737')

        assert headers == {'Authorization': 'Basic abc', 'X-Scope-OrgID': '1831737'}

    def test_empty_string_yields_no_headers(self):
        assert _parse_headers('') == {}


class TestInitOtel:
    def test_no_endpoint_is_a_noop(self, mocker):
        span_setter = mocker.patch(
            'bot.infrastructure.observability.otel.trace.set_tracer_provider'
        )
        settings = Settings(otel_exporter_otlp_endpoint='')

        init_otel(settings, mocker.Mock())

        span_setter.assert_not_called()

    @pytest.mark.parametrize(
        'endpoint', ['https://otlp.example/otlp', 'https://otlp.example/otlp/']
    )
    def test_endpoint_installs_providers(self, mocker, otel_globals, endpoint):
        app = mocker.Mock()
        settings = Settings(
            otel_exporter_otlp_endpoint=endpoint,
            otel_exporter_otlp_headers='Authorization=Basic abc',
        )

        init_otel(settings, app)

        otel_globals['trace.set_tracer_provider'].assert_called_once()
        otel_globals['metrics.set_meter_provider'].assert_called_once()
        otel_globals['set_logger_provider'].assert_called_once()
        otel_globals['FastAPIInstrumentor'].instrument_app.assert_called_once_with(app)

    def test_spans_record_their_self_time(self, mocker, otel_globals, otel_settings):
        reader = InMemoryMetricReader()
        mocker.patch(
            'bot.infrastructure.observability.otel.PeriodicExportingMetricReader',
            return_value=reader,
        )

        init_otel(otel_settings, mocker.Mock())
        provider = otel_globals['trace.set_tracer_provider'].call_args.args[0]
        provider.get_tracer('test').start_span('command.run').end()

        assert 'span.self_time' in _metric_names(reader)

    @pytest.mark.anyio
    async def test_spans_of_a_command_reach_its_trail(self, mocker, otel_globals, otel_settings):
        init_otel(otel_settings, mocker.Mock())
        provider = otel_globals['trace.set_tracer_provider'].call_args.args[0]

        async with CommandTrail.open(
            GroupCommandDataFactory(platform='whatsapp'), ExecutionStore(None)
        ) as trail:
            provider.get_tracer('test').start_span('command.run').end()
            spans, _ = trail.spans.drain()

        assert [span['name'] for span in spans] == ['command.run']

    def test_reports_the_process_gauges(self, mocker, otel_globals, otel_settings):
        reader = InMemoryMetricReader()
        mocker.patch(
            'bot.infrastructure.observability.otel.PeriodicExportingMetricReader',
            return_value=reader,
        )

        init_otel(otel_settings, mocker.Mock())

        assert {'process.memory.rss', 'process.cpu.time'} <= _metric_names(reader)

    def test_bridges_stdlib_logging_into_otel(self, mocker, otel_globals, otel_settings):
        root = mocker.patch('bot.infrastructure.observability.otel.logging.getLogger').return_value

        init_otel(otel_settings, mocker.Mock())

        root.addHandler.assert_called_once_with(otel_globals['LoggingHandler'].return_value)


@pytest.fixture
def exported_logs(mocker, monkeypatch, otel_settings):
    monkeypatch.setenv('LOG_LEVEL', 'INFO')
    for name in (
        'trace.set_tracer_provider',
        'metrics.set_meter_provider',
        'FastAPIInstrumentor',
        'HTTPXClientInstrumentor',
        'AioPikaInstrumentor',
        'OTLPSpanExporter',
        'OTLPMetricExporter',
    ):
        mocker.patch(f'bot.infrastructure.observability.otel.{name}')
    exporter = InMemoryLogRecordExporter()
    mocker.patch('bot.infrastructure.observability.otel.OTLPLogExporter', return_value=exporter)
    install = mocker.patch('bot.infrastructure.observability.otel.set_logger_provider')
    root = logging.getLogger()
    handlers = root.handlers[:]
    configure_logging()
    init_otel(otel_settings, mocker.Mock())
    provider = install.call_args.args[0]
    provider.force_flush()
    exporter.clear()

    def flush():
        provider.force_flush()
        return [exported.log_record for exported in exporter.get_finished_logs()]

    yield flush
    provider.shutdown()
    root.handlers[:] = handlers
    structlog.reset_defaults()


class TestExportedLogs:
    def test_a_structlog_line_ships_once_with_its_fields(self, exported_logs):
        structlog.get_logger('bot.test').info('command_completed', command='oi', error_type=None)

        [record] = exported_logs()

        assert record.severity_text == 'INFO'
        assert (
            record.body.items()
            >= {
                'event': 'command_completed',
                'command': 'oi',
                'error_type': None,
                'level': 'info',
                'logger': 'bot.test',
            }.items()
        )
        assert record.attributes.keys() == {
            'code.file.path',
            'code.function.name',
            'code.line.number',
        }

    def test_a_plain_stdlib_line_still_ships(self, exported_logs):
        logging.getLogger('bot.test').warning('disk %s', 'full')

        [record] = exported_logs()

        assert record.body == 'disk full'


class TestHttpxSpans:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('url', 'expected'),
        [
            (
                'https://api.telegram.org/bot123456:AAsecret-Token_x/getUpdates',
                'https://api.telegram.org/bot<redacted>/getUpdates',
            ),
            ('https://api.example.com/v1/items', 'https://api.example.com/v1/items'),
        ],
    )
    async def test_span_url_hides_telegram_bot_token(
        self, mocker, otel_globals, otel_settings, url, expected
    ):
        init_otel(otel_settings, mocker.Mock())
        instrument = otel_globals['HTTPXClientInstrumentor'].return_value.instrument
        async_hook = instrument.call_args.kwargs.get('async_request_hook')
        exporter = InMemorySpanExporter()
        provider = TracerProvider()
        provider.add_span_processor(SimpleSpanProcessor(exporter))
        transport = httpx.MockTransport(lambda _: httpx.Response(200))

        async with httpx.AsyncClient(transport=transport) as client:
            HTTPXClientInstrumentor.instrument_client(
                client, tracer_provider=provider, request_hook=async_hook
            )
            await client.post(url)

        [span] = exporter.get_finished_spans()
        assert span.attributes['http.url'] == expected

    @pytest.mark.anyio
    async def test_span_names_the_upstream_host(self, mocker, otel_globals, otel_settings):
        init_otel(otel_settings, mocker.Mock())
        instrument = otel_globals['HTTPXClientInstrumentor'].return_value.instrument
        async_hook = instrument.call_args.kwargs.get('async_request_hook')
        exporter = InMemorySpanExporter()
        provider = TracerProvider()
        provider.add_span_processor(SimpleSpanProcessor(exporter))
        transport = httpx.MockTransport(lambda _: httpx.Response(200))

        async with httpx.AsyncClient(transport=transport) as client:
            HTTPXClientInstrumentor.instrument_client(
                client, tracer_provider=provider, request_hook=async_hook
            )
            await client.get('https://api.redgifs.com/v2/gifs/search?tags=Feet')

        [span] = exporter.get_finished_spans()
        assert span.attributes['server.address'] == 'api.redgifs.com'
