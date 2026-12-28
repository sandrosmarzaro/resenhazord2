import asyncio
import base64
import json
import re

import pytest
import sentry_sdk
from fakeredis.aioredis import FakeRedis
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode
from structlog.testing import capture_logs

from bot.adapters.broker.command_consumer import CommandConsumer
from bot.adapters.whatsapp.broker_client import BrokerLookups, broker_whatsapp
from bot.adapters.whatsapp.voice_note import VoiceNote
from bot.data.media.whatsapp_media import WHATSAPP_VIDEO_MAX_BYTES
from bot.domain.commands.base import Command
from bot.domain.exceptions import BotError, DownloadError, ExternalServiceError, ValidationError
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import CommandConfig, Platform
from bot.domain.models.contents.message import (
    AudioContent,
    BotMessage,
    Buffer,
    ImageContent,
    VideoContent,
)
from bot.domain.models.contents.text_content import TextContent
from bot.infrastructure.broker.command_inbox import RedisCommandInbox
from bot.infrastructure.bug_report.execution_store import ExecutionStore
from bot.infrastructure.outside.media_links import MediaLinks
from tests.fixtures.mock_broker import MockBrokerPort

COMMANDS = CommandConsumer.COMMANDS_QUEUE
EXCLUSIVE = CommandConsumer.EXCLUSIVE_QUEUE


def _envelope(
    text: str, jid: str = 'g@g.us', message_id: str | None = None, attempt: int = 1
) -> bytes:
    payload: dict = {
        'id': 'corr-1',
        'data': {
            'text': text,
            'jid': jid,
            'sender_jid': 'u@s.whatsapp.net',
            'message_id': message_id,
        },
        'attempt': attempt,
    }
    return json.dumps(payload).encode()


def _routing_keys(broker: MockBrokerPort) -> list[str]:
    return [routing_key for _, routing_key, _ in broker.published]


def _exhausted_logs(logs: list[dict]) -> list[dict]:
    return [
        {key: log[key] for key in ('log_level', 'attempts', 'error')}
        for log in logs
        if log['event'] == 'command_retries_exhausted'
    ]


class TestDispatch:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.mark.anyio
    async def test_runs_handler_with_command_data_from_envelope(self, mocker):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.return_value = []
        consumer = CommandConsumer(broker, handler, ExecutionStore(None))
        await consumer.start()

        await broker.deliver(COMMANDS, _envelope('ping'))

        passed = handler.handle.await_args.args[0]
        assert passed.text == 'ping'
        assert passed.jid == 'g@g.us'

    @pytest.mark.parametrize(
        ('links_on', 'cap'), [(True, WHATSAPP_VIDEO_MAX_BYTES), (False, None)], ids=['on', 'off']
    )
    @pytest.mark.anyio
    async def test_caps_reply_media_at_whatsapps_limit_once_links_are_on(
        self, mocker, tmp_path, links_on, cap
    ):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.return_value = []
        links = MediaLinks(base_url='http://core', secret=b's' * 32, spool=tmp_path)
        consumer = CommandConsumer(
            broker, handler, ExecutionStore(None), media_links=links if links_on else None
        )
        await consumer.start()

        await broker.deliver(COMMANDS, _envelope('dl'))

        assert handler.handle.await_args.args[0].reply_media_max_bytes == cap

    @pytest.mark.anyio
    async def test_publishes_reply_by_its_routing_key(self, mocker):
        broker = MockBrokerPort()
        message = BotMessage(jid='g@g.us', content=TextContent('pong'))
        handler = mocker.AsyncMock()
        handler.handle.return_value = [message]
        consumer = CommandConsumer(broker, handler, ExecutionStore(None))
        await consumer.start()

        await broker.deliver(COMMANDS, _envelope('ping'))

        exchange, routing_key, body = broker.published[0]
        reply = json.loads(body)
        reply['messages'][0].pop('message_id')
        assert (exchange, routing_key) == ('resenhazord.events', 'reply.whatsapp')
        assert reply == {'id': 'corr-1', 'messages': [message.to_dict()]}

    @pytest.mark.anyio
    async def test_a_status_audio_goes_out_as_a_voice_note(self, mocker, mock_subprocess):
        mock_subprocess(
            'bot.infrastructure.outside.child_process.asyncio.create_subprocess_exec',
            calls=[(b'ogg', b'', 0)],
        )
        broker = MockBrokerPort()
        audio = AudioContent(Buffer(b'mp3'))
        handler = mocker.AsyncMock()
        handler.handle.return_value = [BotMessage(jid='g@g.us', content=audio, group_status=True)]
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()

        await broker.deliver(COMMANDS, _envelope('status'))

        [reply] = json.loads(broker.published[0][2])['messages']
        assert reply['content']['mimetype'] == VoiceNote.MIMETYPE
        assert base64.b64encode(b'ogg').decode() in json.dumps(reply)

    @pytest.mark.anyio
    async def test_tags_the_reply_with_the_command_correlation_id(self, mocker):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.return_value = [BotMessage(jid='g@g.us', content=TextContent('pong'))]
        consumer = CommandConsumer(broker, handler, ExecutionStore(None))
        await consumer.start()

        await broker.deliver(COMMANDS, _envelope('ping'))

        assert broker.correlation_ids == ['corr-1']

    @pytest.mark.anyio
    async def test_publishes_large_media_by_reference_once_links_are_on(self, mocker, tmp_path):
        broker = MockBrokerPort()
        links = MediaLinks(base_url='http://core', secret=b's' * 32, spool=tmp_path)
        image = BotMessage(jid='g@g.us', content=ImageContent(Buffer(b'i' * 10 * 1024 * 1024)))
        handler = mocker.AsyncMock()
        handler.handle.return_value = [image]
        consumer = CommandConsumer(broker, handler, ExecutionStore(None), media_links=links)
        await consumer.start()

        await broker.deliver(COMMANDS, _envelope('dl'))

        [(_, _, body)] = broker.published
        [message] = json.loads(body)['messages']
        assert message['content']['url'].startswith('http://core/media/')

    @pytest.mark.anyio
    async def test_swaps_a_reply_too_large_for_the_gateway_for_a_notice(self, mocker):
        broker = MockBrokerPort()
        image = BotMessage(jid='g@g.us', content=ImageContent(Buffer(b'i' * 18 * 1024 * 1024)))
        handler = mocker.AsyncMock()
        handler.handle.return_value = [image]
        consumer = CommandConsumer(broker, handler, ExecutionStore(None))
        await consumer.start()

        await broker.deliver(COMMANDS, _envelope('dl'))

        [(_, _, body)] = broker.published
        [message] = json.loads(body)['messages']
        assert message['content'] == {
            'type': 'text',
            'text': 'Arquivo muito grande pra mandar por aqui 📦',
        }


class TestMediaReply:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.mark.anyio
    async def test_inlines_buffer_content_as_base64(self, mocker):
        broker = MockBrokerPort()
        message = BotMessage(jid='g@g.us', content=ImageContent(Buffer(b'\x01\x02\x03')))
        handler = mocker.AsyncMock()
        handler.handle.return_value = [message]
        consumer = CommandConsumer(broker, handler, ExecutionStore(None))
        await consumer.start()

        await broker.deliver(COMMANDS, _envelope('ping'))

        _, _, body = broker.published[0]
        content = json.loads(body)['messages'][0]['content']
        assert content['type'] == 'image_buffer'
        assert content['buffer_b64'] == base64.b64encode(b'\x01\x02\x03').decode()

    @pytest.mark.anyio
    async def test_sends_a_video_with_the_thumbnail_ffmpeg_drew(self, mocker):
        broker = MockBrokerPort()
        process = mocker.AsyncMock(returncode=0)
        process.communicate.return_value = (b'jpeg', b'')
        mocker.patch(
            'bot.infrastructure.outside.child_process.asyncio.create_subprocess_exec',
            return_value=process,
        )
        handler = mocker.AsyncMock()
        handler.handle.return_value = [
            BotMessage(jid='g@g.us', content=VideoContent(Buffer(b'mp4')))
        ]
        consumer = CommandConsumer(broker, handler, ExecutionStore(None))
        await consumer.start()

        await broker.deliver(COMMANDS, _envelope(',dl'))

        _, _, body = broker.published[0]
        content = json.loads(body)['messages'][0]['content']
        assert content['jpeg_thumbnail'] == base64.b64encode(b'jpeg').decode()


class TestRetry:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.mark.anyio
    async def test_external_error_schedules_a_retry(self, mocker):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.side_effect = ExternalServiceError('api down')
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()

        await broker.deliver(COMMANDS, _envelope('ping'))

        assert broker.published == [('', 'commands.retry.5s', _envelope('ping', attempt=2))]

    @pytest.mark.anyio
    async def test_unanswered_gateway_rpc_schedules_a_retry(self, mocker):
        broker = MockBrokerPort()
        broker.rpc_never_replies = True
        mocker.patch.object(BrokerLookups, 'TIMEOUT_SECONDS', 0)
        whatsapp = broker_whatsapp(broker, broker)

        async def look_up_group(*_args, **_kwargs):
            return await whatsapp.lookups.group_metadata('g@g.us')

        handler = mocker.AsyncMock()
        handler.handle.side_effect = look_up_group
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()

        await broker.deliver(COMMANDS, _envelope('ping'))

        assert broker.published == [('', 'commands.retry.5s', _envelope('ping', attempt=2))]

    @pytest.mark.anyio
    async def test_retry_logs_the_attempt_that_failed(self, mocker):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.side_effect = ExternalServiceError('api down')
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()

        with capture_logs() as logs:
            await broker.deliver(COMMANDS, _envelope('ping', attempt=2))

        scheduled = [log for log in logs if log['event'] == 'command_retry_scheduled']
        assert [(log['attempts'], log['error']) for log in scheduled] == [(2, 'api down')]

    @pytest.mark.anyio
    async def test_exhausted_retries_go_to_dlq_with_error_reply(self, mocker):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.side_effect = ExternalServiceError('still down')
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()

        await broker.deliver(COMMANDS, _envelope('ping', attempt=CommandConsumer.MAX_ATTEMPTS))

        assert _routing_keys(broker) == ['commands.dlq', 'reply.whatsapp']

    @pytest.mark.anyio
    async def test_download_error_skips_the_retry_ladder(self, mocker):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.side_effect = DownloadError('video gone')
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()

        await broker.deliver(COMMANDS, _envelope('ping'))

        assert _routing_keys(broker) == ['commands.dlq', 'reply.whatsapp']

    @pytest.mark.anyio
    async def test_download_error_dlq_logs_at_warning(self, mocker):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.side_effect = DownloadError('video gone')
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()

        with capture_logs() as logs:
            await broker.deliver(COMMANDS, _envelope('ping'))

        assert _exhausted_logs(logs) == [
            {'log_level': 'warning', 'attempts': 1, 'error': 'video gone'}
        ]
        assert [log for log in logs if log['log_level'] == 'error'] == []

    @pytest.mark.anyio
    async def test_exhausted_external_error_dlq_logs_at_error(self, mocker):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.side_effect = ExternalServiceError('still down')
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()

        with capture_logs() as logs:
            await broker.deliver(COMMANDS, _envelope('ping', attempt=CommandConsumer.MAX_ATTEMPTS))

        assert _exhausted_logs(logs) == [
            {'log_level': 'error', 'attempts': CommandConsumer.MAX_ATTEMPTS, 'error': 'still down'}
        ]

    @pytest.mark.anyio
    async def test_validation_error_replies_without_retry(self, mocker):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.side_effect = ValidationError('bad input')
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()

        await broker.deliver(COMMANDS, _envelope('ping'))

        assert _routing_keys(broker) == ['reply.whatsapp']


class TestErrors:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.mark.anyio
    async def test_bot_error_publishes_user_message_reply(self, mocker):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.side_effect = BotError('nope')
        consumer = CommandConsumer(broker, handler, ExecutionStore(None))
        await consumer.start()

        await broker.deliver(COMMANDS, _envelope('ping'))

        _, _, body = broker.published[0]
        reply = json.loads(body)
        assert reply['messages'][0]['content']['text'] == 'nope'

    @pytest.mark.anyio
    async def test_unexpected_error_publishes_generic_error_reply(self, mocker):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.side_effect = NotImplementedError('download_media unsupported')
        consumer = CommandConsumer(broker, handler, ExecutionStore(None))
        await consumer.start()

        await broker.deliver(COMMANDS, _envelope('ping'))

        _, _, body = broker.published[0]
        reply = json.loads(body)
        assert reply['messages'][0]['content']['text'] == 'Ocorreu um erro ao executar o comando.'

    @pytest.mark.anyio
    async def test_no_match_publishes_empty_terminal_reply(self, mocker):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.return_value = None
        consumer = CommandConsumer(broker, handler, ExecutionStore(None))
        await consumer.start()

        await broker.deliver(COMMANDS, _envelope('ping'))

        _, _, body = broker.published[0]
        assert json.loads(body) == {'id': 'corr-1', 'messages': []}


def _event_tags() -> dict:
    return sentry_sdk.get_isolation_scope().apply_to_event({}, {}).get('tags') or {}


class TestSentryScope:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.mark.anyio
    async def test_tags_events_raised_while_handling_with_the_correlation_id(self, mocker):
        seen: list[dict] = []

        async def handle(_, *, on_match):
            seen.append(_event_tags())
            return []

        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.side_effect = handle
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()

        await broker.deliver(COMMANDS, _envelope('ping'))

        assert seen[0]['correlation_id'] == 'corr-1'

    @pytest.mark.anyio
    async def test_correlation_tag_does_not_outlive_the_command(self, mocker):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.return_value = []
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()

        await broker.deliver(COMMANDS, _envelope('ping'))

        assert 'correlation_id' not in _event_tags()


class TestTracePropagation:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.mark.anyio
    async def test_extracts_parent_context_from_envelope(self, mocker):
        extract = mocker.patch('bot.adapters.broker.command_consumer.extract_trace_context')
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.return_value = []
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()

        await broker.deliver(COMMANDS, _envelope('ping'))

        extract.assert_called_once()
        assert extract.call_args.args[0]['id'] == 'corr-1'

    @pytest.mark.anyio
    async def test_injects_trace_context_into_reply(self, mocker):
        inject = mocker.patch('bot.adapters.broker.reply_ceiling.inject_trace_context')
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.return_value = []
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()

        await broker.deliver(COMMANDS, _envelope('ping'))

        inject.assert_called_once()
        assert 'messages' in inject.call_args.args[0]


class TestSpanStatus:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.fixture
    def spans(self, mocker):
        exporter = InMemorySpanExporter()
        provider = TracerProvider()
        provider.add_span_processor(SimpleSpanProcessor(exporter))
        mocker.patch('bot.adapters.broker.command_consumer._tracer', provider.get_tracer('test'))
        return exporter

    @staticmethod
    async def _run(mocker, outcome) -> None:
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.side_effect = outcome
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()
        await broker.deliver(COMMANDS, _envelope('ping'))

    @pytest.mark.anyio
    async def test_unexpected_error_marks_span_as_error(self, mocker, spans):
        await self._run(mocker, NotImplementedError('download_media unsupported'))

        span = spans.get_finished_spans()[0]
        assert span.status.status_code is StatusCode.ERROR

    @pytest.mark.anyio
    async def test_error_status_names_the_type_without_the_message(self, mocker, spans):
        await self._run(mocker, RuntimeError('GET https://api.telegram.org/bot123:secret/x'))

        span = spans.get_finished_spans()[0]
        assert span.status.description == 'RuntimeError'
        assert not span.events

    @pytest.mark.anyio
    async def test_external_error_status_names_the_type_without_the_message(self, mocker, spans):
        await self._run(mocker, ExternalServiceError('https://x.test/?api_key=secret'))

        span = spans.get_finished_spans()[0]
        assert span.status.description == 'ExternalServiceError'

    @pytest.mark.anyio
    async def test_external_error_marks_span_as_error(self, mocker, spans):
        await self._run(mocker, ExternalServiceError('api down'))

        span = spans.get_finished_spans()[0]
        assert span.status.status_code is StatusCode.ERROR

    @pytest.mark.anyio
    async def test_bot_error_leaves_span_status_unset(self, mocker, spans):
        await self._run(mocker, BotError('nope'))

        span = spans.get_finished_spans()[0]
        assert span.status.status_code is StatusCode.UNSET


class TestMetrics:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @staticmethod
    def _span(mocker):
        tracer = mocker.patch('bot.adapters.broker.command_consumer._tracer')
        return tracer.start_as_current_span.return_value.__enter__.return_value

    @pytest.mark.anyio
    async def test_success_tags_span_with_success_outcome(self, mocker):
        span = self._span(mocker)
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.return_value = []
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()

        await broker.deliver(COMMANDS, _envelope('ping'))

        span.set_attribute.assert_called_once_with('command.outcome', 'success')

    @pytest.mark.anyio
    async def test_bot_error_tags_span_with_bot_error_outcome(self, mocker):
        span = self._span(mocker)
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.side_effect = BotError('nope')
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()

        await broker.deliver(COMMANDS, _envelope('ping'))

        span.set_attribute.assert_called_once_with('command.outcome', 'bot_error')

    @pytest.mark.anyio
    async def test_unexpected_error_tags_span_with_unexpected_error_outcome(self, mocker):
        span = self._span(mocker)
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.side_effect = NotImplementedError('download_media unsupported')
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()

        await broker.deliver(COMMANDS, _envelope('ping'))

        span.set_attribute.assert_called_once_with('command.outcome', 'unexpected_error')

    @pytest.mark.anyio
    async def test_scheduled_retry_tags_external_outcome_and_counts_retry(self, mocker):
        span = self._span(mocker)
        retries = mocker.patch('bot.infrastructure.observability.metrics._retries')
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.side_effect = ExternalServiceError('api down')
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()

        await broker.deliver(COMMANDS, _envelope('ping'))

        span.set_attribute.assert_called_once_with('command.outcome', 'external_error')
        retries.add.assert_called_once_with(1)

    @pytest.mark.anyio
    async def test_counts_the_delivery_in_flight_until_it_is_answered(self, mocker):
        self._span(mocker)
        in_flight = mocker.patch('bot.infrastructure.observability.metrics._in_flight')
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.return_value = []
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()

        await broker.deliver(COMMANDS, _envelope('ping'))

        assert [call.args for call in in_flight.add.call_args_list] == [(1,), (-1,)]

    @pytest.mark.anyio
    async def test_exhausted_retries_count_dlq(self, mocker):
        self._span(mocker)
        dlq = mocker.patch('bot.infrastructure.observability.metrics._dlq')
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.side_effect = ExternalServiceError('still down')
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()

        await broker.deliver(COMMANDS, _envelope('ping', attempt=CommandConsumer.MAX_ATTEMPTS))

        dlq.add.assert_called_once_with(1)


class TestRedelivery:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.fixture
    def inbox(self):
        return RedisCommandInbox(FakeRedis())

    @pytest.mark.anyio
    async def test_redelivered_command_is_skipped(self, mocker, inbox):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.return_value = []
        await CommandConsumer(broker, handler, ExecutionStore(None), inbox=inbox).start()
        body = _envelope('ping', message_id='MSG-1')

        await broker.deliver(COMMANDS, body)
        await broker.deliver(COMMANDS, body)

        assert handler.handle.await_count == 1
        assert _routing_keys(broker) == ['reply.whatsapp']

    @pytest.mark.anyio
    async def test_scheduled_retry_still_runs(self, mocker, inbox):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.side_effect = [ExternalServiceError('api down'), []]
        await CommandConsumer(broker, handler, ExecutionStore(None), inbox=inbox).start()
        await broker.deliver(COMMANDS, _envelope('ping', message_id='MSG-1'))
        [(_, _, retry_body)] = broker.published

        await broker.deliver(COMMANDS, retry_body)

        assert handler.handle.await_count == 2

    @pytest.mark.anyio
    async def test_command_without_message_id_always_runs(self, mocker, inbox):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.return_value = []
        await CommandConsumer(broker, handler, ExecutionStore(None), inbox=inbox).start()
        body = _envelope('ping')

        await broker.deliver(COMMANDS, body)
        await broker.deliver(COMMANDS, body)

        assert handler.handle.await_count == 2

    @pytest.mark.anyio
    async def test_same_message_id_in_another_chat_runs(self, mocker, inbox):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.return_value = []
        await CommandConsumer(broker, handler, ExecutionStore(None), inbox=inbox).start()

        await broker.deliver(COMMANDS, _envelope('ping', jid='a@g.us', message_id='MSG-1'))
        await broker.deliver(COMMANDS, _envelope('ping', jid='b@g.us', message_id='MSG-1'))

        assert handler.handle.await_count == 2

    @pytest.mark.anyio
    async def test_replayed_dead_letter_runs_again(self, mocker, inbox):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.side_effect = [ExternalServiceError('still down'), []]
        await CommandConsumer(broker, handler, ExecutionStore(None), inbox=inbox).start()
        body = _envelope('ping', message_id='MSG-1')
        await broker.deliver(
            COMMANDS, _envelope('ping', message_id='MSG-1', attempt=CommandConsumer.MAX_ATTEMPTS)
        )
        replayed = {**json.loads(body), 'replayed': True}

        await broker.deliver(COMMANDS, json.dumps(replayed).encode())

        assert handler.handle.await_count == 2


class _HeldHandler:
    """Keeps every command running until released, to deliver another one meanwhile."""

    def __init__(self) -> None:
        self.runs = 0
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    async def handle(self, data, *, on_match):
        self.runs += 1
        self.started.set()
        await self.release.wait()
        return []


class TestConcurrentDelivery:
    # Long enough for a skipped delivery to finish, short enough to fail fast when it doesn't.
    SKIP_DEADLINE_SECONDS = 0.05
    BOTH_RAN = 2

    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.fixture
    def inbox(self):
        return RedisCommandInbox(FakeRedis())

    async def _deliver_while_running(
        self, broker: MockBrokerPort, handler: _HeldHandler, first: bytes, second: bytes
    ) -> None:
        running = asyncio.create_task(broker.deliver(COMMANDS, first))
        await handler.started.wait()
        duplicate = asyncio.create_task(broker.deliver(COMMANDS, second))
        await asyncio.wait({duplicate}, timeout=self.SKIP_DEADLINE_SECONDS)
        handler.release.set()
        await asyncio.gather(running, duplicate)

    @pytest.mark.anyio
    async def test_same_message_while_running_runs_and_replies_once(self, inbox):
        broker = MockBrokerPort()
        handler = _HeldHandler()
        await CommandConsumer(broker, handler, ExecutionStore(None), inbox=inbox).start()
        body = _envelope('ping', message_id='MSG-1')

        await self._deliver_while_running(broker, handler, body, body)

        assert handler.runs == 1
        assert _routing_keys(broker) == ['reply.whatsapp']

    @pytest.mark.anyio
    async def test_commands_without_message_id_both_run(self, inbox):
        broker = MockBrokerPort()
        handler = _HeldHandler()
        await CommandConsumer(broker, handler, ExecutionStore(None), inbox=inbox).start()
        body = _envelope('ping')

        await self._deliver_while_running(broker, handler, body, body)

        assert handler.runs == self.BOTH_RAN

    @pytest.mark.anyio
    async def test_same_id_in_another_chat_runs_while_the_first_runs(self, inbox):
        broker = MockBrokerPort()
        handler = _HeldHandler()
        await CommandConsumer(broker, handler, ExecutionStore(None), inbox=inbox).start()
        first = _envelope('ping', jid='a@g.us', message_id='MSG-1')
        second = _envelope('ping', jid='b@g.us', message_id='MSG-1')

        await self._deliver_while_running(broker, handler, first, second)

        assert handler.runs == self.BOTH_RAN

    @pytest.mark.anyio
    async def test_redelivery_after_a_crash_runs_on_the_restarted_consumer(self, inbox):
        crashed_broker = MockBrokerPort()
        crashed_handler = _HeldHandler()
        await CommandConsumer(
            crashed_broker, crashed_handler, ExecutionStore(None), inbox=inbox
        ).start()
        body = _envelope('ping', message_id='MSG-1')
        running = asyncio.create_task(crashed_broker.deliver(COMMANDS, body))
        await crashed_handler.started.wait()
        running.cancel()
        await asyncio.wait({running})
        broker = MockBrokerPort()
        handler = _HeldHandler()
        handler.release.set()
        await CommandConsumer(broker, handler, ExecutionStore(None), inbox=inbox).start()

        await broker.deliver(COMMANDS, body)

        assert handler.runs == 1
        assert _routing_keys(broker) == ['reply.whatsapp']

    @pytest.mark.anyio
    async def test_message_runs_again_once_a_failed_run_let_it_go(self, inbox):
        broker = MockBrokerPort()
        handler = _HeldHandler()
        await CommandConsumer(broker, handler, ExecutionStore(None), inbox=inbox).start()
        body = _envelope('ping', message_id='MSG-1')
        running = asyncio.create_task(broker.deliver(COMMANDS, body))
        await handler.started.wait()
        running.cancel()
        await asyncio.wait({running})
        handler.release.set()

        await broker.deliver(COMMANDS, body)

        assert handler.runs == self.BOTH_RAN


class _LaneCommand(Command):
    def __init__(self, *, exclusive: bool) -> None:
        super().__init__()
        self._exclusive = exclusive

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(name='dl', exclusive=self._exclusive)

    @property
    def menu_description(self) -> str:
        return ''

    async def execute(self, data, parsed):
        return []


class _LinkLaneCommand(_LaneCommand):
    """Exclusive only for the runs that download a link, like ,stic."""

    def is_exclusive(self, data: CommandData) -> bool:
        return data.text.startswith('link')


class _LaneHandler:
    """Matches every text to one command and records the texts it ran."""

    def __init__(self, command: Command) -> None:
        self._command = command
        self.ran: list[str] = []

    async def handle(self, data, *, on_match):
        if on_match:
            await on_match(self._command, data)
        self.ran.append(data.text)
        return []


class TestExclusiveQueue:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @staticmethod
    async def _consumer(command: Command, **options) -> tuple[MockBrokerPort, _LaneHandler]:
        broker = MockBrokerPort()
        handler = _LaneHandler(command)
        await CommandConsumer(broker, handler, ExecutionStore(None), **options).start()
        return broker, handler

    @staticmethod
    def _moved(broker: MockBrokerPort) -> list[bytes]:
        return [body for _, routing_key, body in broker.published if routing_key == EXCLUSIVE]

    @pytest.mark.anyio
    async def test_moves_an_exclusive_command_to_its_own_queue_without_running_it(self):
        broker, handler = await self._consumer(_LaneCommand(exclusive=True))

        await broker.deliver(COMMANDS, _envelope('dl'))

        assert broker.published[0][:2] == ('', EXCLUSIVE)
        assert handler.ran == []

    @pytest.mark.anyio
    async def test_the_moved_command_keeps_its_envelope(self):
        broker, _ = await self._consumer(_LaneCommand(exclusive=True))

        await broker.deliver(COMMANDS, _envelope('dl', message_id='MSG-1'))

        moved = json.loads(self._moved(broker)[0])
        del moved['handed_off_at']
        assert moved == json.loads(_envelope('dl', message_id='MSG-1'))

    @pytest.mark.anyio
    async def test_runs_the_moved_command_from_its_queue_and_replies(self, mocker):
        broker, handler = await self._consumer(
            _LaneCommand(exclusive=True), inbox=RedisCommandInbox(FakeRedis())
        )
        await broker.deliver(COMMANDS, _envelope('dl', message_id='MSG-1'))

        await broker.deliver(EXCLUSIVE, self._moved(broker)[0])

        assert handler.ran == ['dl']
        assert _routing_keys(broker) == [EXCLUSIVE, 'reply.whatsapp']

    @pytest.mark.anyio
    async def test_other_commands_run_from_the_commands_queue(self):
        broker, handler = await self._consumer(_LaneCommand(exclusive=False))

        await broker.deliver(COMMANDS, _envelope('ping'))

        assert handler.ran == ['ping']
        assert _routing_keys(broker) == ['reply.whatsapp']

    @pytest.mark.anyio
    async def test_a_command_moves_only_for_the_runs_that_need_it(self):
        broker, handler = await self._consumer(_LinkLaneCommand(exclusive=False))

        await broker.deliver(COMMANDS, _envelope('link'))
        await broker.deliver(COMMANDS, _envelope('media'))

        assert handler.ran == ['media']
        assert _routing_keys(broker) == [EXCLUSIVE, 'reply.whatsapp']

    @pytest.mark.anyio
    async def test_consumes_the_exclusive_queue_one_command_at_a_time(self):
        broker, _ = await self._consumer(_LaneCommand(exclusive=True))

        assert broker.prefetches == {COMMANDS: None, EXCLUSIVE: 1}

    @pytest.mark.anyio
    async def test_times_how_long_the_moved_command_waited_for_its_turn(self, mocker):
        lane_wait = mocker.patch('bot.infrastructure.observability.metrics._lane_wait')
        clock = mocker.patch('bot.adapters.broker.command_consumer.time')
        clock.time.side_effect = [100.0, 102.5]
        broker, _ = await self._consumer(_LaneCommand(exclusive=True))
        await broker.deliver(COMMANDS, _envelope('dl'))

        await broker.deliver(EXCLUSIVE, self._moved(broker)[0])

        lane_wait.record.assert_called_once_with(2500.0)

    @pytest.mark.anyio
    async def test_other_commands_never_wait_for_a_turn(self, mocker):
        lane_wait = mocker.patch('bot.infrastructure.observability.metrics._lane_wait')
        broker, _ = await self._consumer(_LaneCommand(exclusive=False))

        await broker.deliver(COMMANDS, _envelope('ping'))

        lane_wait.record.assert_not_called()

    @pytest.mark.anyio
    async def test_tags_the_span_of_the_move_as_handed_off(self, mocker):
        tracer = mocker.patch('bot.adapters.broker.command_consumer._tracer')
        span = tracer.start_as_current_span.return_value.__enter__.return_value
        broker, _ = await self._consumer(_LaneCommand(exclusive=True))

        await broker.deliver(COMMANDS, _envelope('dl'))

        span.set_attribute.assert_called_once_with('command.outcome', 'handed_off')


_TRACE_ID = '0af7651916cd43dd8448eb211c80319c'
# The shape Baileys gives its own outgoing ids, so a Python-made one looks the same.
_WHATSAPP_MESSAGE_ID = re.compile(r'3EB0[0-9A-F]{18}')
_TRACEPARENT = f'00-{_TRACE_ID}-b7ad6b7169203331-01'
_FULL_PAYLOAD = {
    'text': ',sticker',
    'jid': 'g@g.us',
    'sender_jid': 'u@s.whatsapp.net',
    'participant': 'p@s.whatsapp.net',
    'is_group': True,
    'expiration': 86400,
    'mentioned_jids': ['m@s.whatsapp.net'],
    'quoted_message_id': 'Q-1',
    'quoted_text': 'quoted',
    'media_type': 'image',
    'media_source': 'quoted',
    'media_is_animated': True,
    'media_caption': 'caption',
    'media_buffer_b64': base64.b64encode(b'media').decode(),
    'media_audio_b64': base64.b64encode(b'audio').decode(),
    'message_id': 'MSG-1',
    'push_name': 'Fulano',
}


def _full_envelope(**extra: object) -> dict:
    return {'id': 'corr-1', 'traceparent': _TRACEPARENT, 'data': _FULL_PAYLOAD, **extra}


class _RecordingInbox:
    """Records which routing keys had a publish when each message was marked answered."""

    def __init__(self, broker: MockBrokerPort) -> None:
        self._broker = broker
        self.marked: list[tuple[str, list[str]]] = []

    async def is_done(self, key: str) -> bool:
        return False

    async def mark_done(self, key: str) -> None:
        self.marked.append((key, _routing_keys(self._broker)))


class TestQueueContract:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.mark.anyio
    async def test_maps_every_payload_field_into_command_data(self, mocker):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.return_value = []
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()

        await broker.deliver(COMMANDS, json.dumps(_full_envelope()).encode())

        assert handler.handle.await_args.args[0] == CommandData(
            text=',sticker',
            jid='g@g.us',
            sender_jid='u@s.whatsapp.net',
            participant='p@s.whatsapp.net',
            is_group=True,
            expiration=86400,
            mentioned_jids=['m@s.whatsapp.net'],
            quoted_message_id='Q-1',
            quoted_text='quoted',
            media_type='image',
            media_source='quoted',
            media_is_animated=True,
            media_caption='caption',
            media_buffer=b'media',
            media_audio=b'audio',
            message_id='MSG-1',
            push_name='Fulano',
            platform=Platform.WHATSAPP,
        )

    @pytest.mark.anyio
    async def test_reply_body_is_pinned(self, mocker):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.return_value = [
            BotMessage(jid='g@g.us', content=TextContent('pong')),
            BotMessage(jid='g@g.us', content=ImageContent(Buffer(b'\x01\x02\x03'), caption='oi')),
        ]
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()

        await broker.deliver(COMMANDS, json.dumps(_full_envelope()).encode())

        exchange, routing_key, body = broker.published[0]
        reply = json.loads(body)
        assert (exchange, routing_key) == ('resenhazord.events', 'reply.whatsapp')
        assert reply.pop('traceparent').split('-')[1] == _TRACE_ID
        for message in reply['messages']:
            assert _WHATSAPP_MESSAGE_ID.fullmatch(message.pop('message_id'))
        assert reply == {
            'id': 'corr-1',
            'messages': [
                {'jid': 'g@g.us', 'content': {'type': 'text', 'text': 'pong'}},
                {
                    'jid': 'g@g.us',
                    'content': {
                        'type': 'image_buffer',
                        'view_once': True,
                        'caption': 'oi',
                        'buffer_b64': 'AQID',
                    },
                },
            ],
        }

    @pytest.mark.anyio
    async def test_retry_republishes_the_envelope_with_the_next_attempt(self, mocker):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.side_effect = ExternalServiceError('api down')
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()
        envelope = {**_full_envelope(), 'attempt': CommandConsumer.MAX_ATTEMPTS - 1}

        await broker.deliver(COMMANDS, json.dumps(envelope).encode())

        [(_, retry_key, retry_body)] = broker.published
        assert (retry_key, json.loads(retry_body)) == (
            'commands.retry.30s',
            {**envelope, 'attempt': CommandConsumer.MAX_ATTEMPTS},
        )

    @pytest.mark.anyio
    async def test_dead_letter_is_the_envelope_as_received_then_the_error_reply(self, mocker):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.side_effect = ExternalServiceError('still down')
        await CommandConsumer(broker, handler, ExecutionStore(None)).start()
        envelope = {**_full_envelope(), 'attempt': CommandConsumer.MAX_ATTEMPTS}

        await broker.deliver(COMMANDS, json.dumps(envelope).encode())

        (dlq_exchange, dlq_key, dlq_body), (reply_exchange, reply_key, reply_body) = (
            broker.published
        )
        assert (dlq_exchange, dlq_key, json.loads(dlq_body)) == ('', 'commands.dlq', envelope)
        assert (reply_exchange, reply_key) == ('resenhazord.events', 'reply.whatsapp')
        assert json.loads(reply_body)['messages'][0]['content']['text'] == 'still down'

    @pytest.mark.anyio
    async def test_marks_the_chat_scoped_message_id_answered_after_the_reply(self, mocker):
        broker = MockBrokerPort()
        inbox = _RecordingInbox(broker)
        handler = mocker.AsyncMock()
        handler.handle.return_value = []
        await CommandConsumer(broker, handler, ExecutionStore(None), inbox=inbox).start()

        await broker.deliver(COMMANDS, json.dumps(_full_envelope()).encode())

        assert inbox.marked == [('g@g.us:MSG-1', ['reply.whatsapp'])]


class TestReplyIds:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.fixture
    def store(self):
        return ExecutionStore(FakeRedis())

    @staticmethod
    async def _replies(
        mocker, messages=None, error=None, attempt=3, store=None
    ) -> tuple[MockBrokerPort, list[dict]]:
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        handler.handle.return_value = messages
        handler.handle.side_effect = error
        await CommandConsumer(broker, handler, store or ExecutionStore(None)).start()
        await broker.deliver(COMMANDS, _envelope('ping', attempt=attempt))
        bodies = [json.loads(body) for _, key, body in broker.published if key == 'reply.whatsapp']
        return broker, [message for body in bodies for message in body['messages']]

    @pytest.mark.anyio
    async def test_every_reply_gets_its_own_id(self, mocker):
        messages = [BotMessage(jid='g@g.us', content=TextContent(text)) for text in ('a', 'b')]

        _, replies = await self._replies(mocker, messages)

        assert len({reply['message_id'] for reply in replies}) == 2

    @pytest.mark.anyio
    async def test_a_group_status_gets_none(self, mocker):
        status = BotMessage(jid='g@g.us', content=TextContent('bom dia'), group_status=True)

        _, [reply] = await self._replies(mocker, [status])

        assert 'message_id' not in reply

    @pytest.mark.anyio
    async def test_the_record_is_found_by_the_reply_id(self, mocker, store):
        _, [reply] = await self._replies(
            mocker, [BotMessage(jid='g@g.us', content=TextContent('pong'))], store=store
        )

        record = await store.find(Platform.WHATSAPP, 'g@g.us', reply['message_id'])

        assert (record['correlation_id'], record['attempt'], record['replies']) == (
            'corr-1',
            3,
            {reply['message_id']: 'pong'},
        )

    @pytest.mark.anyio
    async def test_a_media_reply_is_remembered_by_its_caption(self, mocker, store):
        image = BotMessage(jid='g@g.us', content=ImageContent(Buffer(b'\x01'), caption='oi'))

        _, [reply] = await self._replies(mocker, [image], store=store)

        record = await store.find(Platform.WHATSAPP, 'g@g.us', reply['message_id'])
        assert record['replies'] == {reply['message_id']: 'oi'}

    @pytest.mark.anyio
    async def test_a_media_reply_without_caption_is_remembered_by_its_type(self, mocker, store):
        image = BotMessage(jid='g@g.us', content=ImageContent(Buffer(b'\x01')))

        _, [reply] = await self._replies(mocker, [image], store=store)

        record = await store.find(Platform.WHATSAPP, 'g@g.us', reply['message_id'])
        assert record['replies'] == {reply['message_id']: 'image_buffer'}

    @pytest.mark.anyio
    async def test_an_error_reply_is_recorded_too(self, mocker, store):
        _, [reply] = await self._replies(mocker, error=BotError('Moeda inválida'), store=store)

        record = await store.find(Platform.WHATSAPP, 'g@g.us', reply['message_id'])
        assert record['replies'] == {reply['message_id']: 'Moeda inválida'}

    @pytest.mark.anyio
    async def test_a_scheduled_retry_stores_nothing(self, mocker, store):
        await self._replies(mocker, error=ExternalServiceError('api down'), attempt=1, store=store)

        assert await store._redis.keys('*') == []

    @pytest.mark.anyio
    async def test_a_redelivered_command_records_its_attempt(self, mocker, store):
        broker = MockBrokerPort()
        handler = mocker.AsyncMock()
        pong = BotMessage(jid='g@g.us', content=TextContent('pong'))
        handler.handle.side_effect = [ExternalServiceError('api down'), [pong]]
        await CommandConsumer(broker, handler, store).start()
        await broker.deliver(COMMANDS, _envelope('ping'))
        [(_, _, retry_body)] = broker.published
        broker.published.clear()

        await broker.deliver(COMMANDS, retry_body)

        [body] = [body for _, key, body in broker.published if key == 'reply.whatsapp']
        [reply] = json.loads(body)['messages']
        record = await store.find(Platform.WHATSAPP, 'g@g.us', reply['message_id'])
        assert record['attempt'] == 2
