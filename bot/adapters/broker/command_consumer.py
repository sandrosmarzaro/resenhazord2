import json
import time
from collections.abc import Awaitable, Callable
from functools import partial
from typing import Any, ClassVar

import sentry_sdk
import structlog
import structlog.contextvars
from opentelemetry import trace
from opentelemetry.trace import StatusCode

from bot.adapters.broker.command_envelope import CommandEnvelope
from bot.adapters.broker.delivery_guard import DeliveryGuard
from bot.adapters.broker.reply_ceiling import ReplyCeiling
from bot.adapters.broker.retry_router import RetryRouter
from bot.adapters.whatsapp.video_thumbnail import VideoThumbnail
from bot.adapters.whatsapp.voice_note import VoiceNote
from bot.application.commands.command_handler import CommandHandler
from bot.data.platform.broker_topology import (
    COMMANDS_QUEUE,
    DEAD_LETTER_QUEUE,
    DEFAULT_EXCHANGE,
    EVENTS_EXCHANGE,
    EXCLUSIVE_COMMANDS_QUEUE,
    WHATSAPP_REPLY_KEY,
)
from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.exceptions import BotError, ExternalServiceError
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.contents.message import BotMessage
from bot.infrastructure.broker.trace_propagation import extract_trace_context
from bot.infrastructure.bug_report.command_trail import CommandTrail
from bot.infrastructure.bug_report.execution_store import ExecutionStore
from bot.infrastructure.observability.metrics import record_lane_wait, track_in_flight
from bot.infrastructure.outside.media_links import MediaLinks
from bot.ports.platform.broker_port import BrokerPort, Delivery
from bot.ports.platform.command_inbox_port import CommandInboxPort

logger = structlog.get_logger()
_tracer = trace.get_tracer(__name__)


class _HandedOffError(Exception):
    """Stops the commands consumer once a run turns out exclusive: its own queue runs it."""


class CommandConsumer:
    COMMANDS_QUEUE = COMMANDS_QUEUE
    EXCLUSIVE_QUEUE = EXCLUSIVE_COMMANDS_QUEUE
    # One exclusive command at a time, from the moment it matches until its reply is
    # published: serializing a media reply is the memory peak, not running the command.
    EXCLUSIVE_PREFETCH: ClassVar[int] = 1
    DLQ_QUEUE = DEAD_LETTER_QUEUE
    MAX_ATTEMPTS: ClassVar[int] = RetryRouter.MAX_ATTEMPTS
    DOWNLOAD_MAX_ATTEMPTS: ClassVar[int] = RetryRouter.DOWNLOAD_MAX_ATTEMPTS
    MS_PER_SECOND: ClassVar[int] = 1000
    UNEXPECTED_ERROR_MESSAGE: ClassVar[str] = 'Ocorreu um erro ao executar o comando.'

    def __init__(
        self,
        broker: BrokerPort,
        command_handler: CommandHandler,
        executions: ExecutionStore,
        *,
        inbox: CommandInboxPort | None = None,
        media_links: MediaLinks | None = None,
    ) -> None:
        self._broker = broker
        self._executions = executions
        self._media_links = media_links
        self._command_handler = command_handler
        self._delivery = DeliveryGuard(inbox)
        self._retries = RetryRouter(broker, self.DLQ_QUEUE)

    async def start(self) -> None:
        # The broker declared the replies, retry ladder and DLQ queues at connect (ADR 0017).
        # A failed command waits in the ladder step for its attempt, then dead-letters
        # back to the quorum queue; the DLQ is terminal (ADR 0004).
        # An exclusive command waiting its turn sits in its own queue, so it holds none
        # of the commands consumer's slots (#595).
        await self._broker.consume(self.COMMANDS_QUEUE, partial(self._handle, in_lane=False))
        await self._broker.consume(
            self.EXCLUSIVE_QUEUE,
            partial(self._handle, in_lane=True),
            prefetch=self.EXCLUSIVE_PREFETCH,
        )

    async def _handle(self, delivery: Delivery, *, in_lane: bool) -> None:
        # A fresh Sentry isolation scope per message: set_tag mutates the scope object,
        # which the consume tasks share by reference, so the last command's tags used to
        # stamp later, unrelated events (e.g. the deploy shutdown error).
        track_in_flight(1)
        try:
            with sentry_sdk.isolation_scope():
                envelope = json.loads(delivery.body)
                if in_lane:
                    record_lane_wait((time.time() - envelope['handed_off_at']) * self.MS_PER_SECOND)
                await self._process(envelope, envelope.get('attempt', 1), in_lane=in_lane)
        finally:
            track_in_flight(-1)

    async def _process(self, envelope: dict[str, Any], attempt: int, *, in_lane: bool) -> None:
        command_data = CommandEnvelope.to_command_data(
            envelope['data'], by_reference=self._media_links is not None
        )

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            correlation_id=envelope['id'],
            jid=command_data.jid,
            sender=command_data.sender_jid,
        )
        # Same id on every Sentry event for this command, so one filter spans both
        # processes and the retry/DLQ hops (§12). Each delivery runs in its own task,
        # under its own isolation scope, so concurrent commands keep their own tags.
        sentry_sdk.set_tag('correlation_id', envelope['id'])

        # The lane runs one command at a time, so a duplicate can't run beside it there,
        # and the commands consumer still holds the claim while it moves one over.
        if in_lane:
            await self._answer(envelope, command_data, attempt, None)
            return
        with self._delivery.claim(envelope) as claimed:
            if not claimed:
                logger.info('command_duplicate_skipped')
                return
            await self._answer(envelope, command_data, attempt, self._hand_off_exclusive)

    async def _answer(
        self,
        envelope: dict[str, Any],
        command_data: CommandData,
        attempt: int,
        on_match: Callable[[Command, CommandData], Awaitable[None]] | None,
    ) -> None:
        if await self._delivery.already_answered(envelope):
            logger.info('command_redelivery_skipped')
            return

        # Continue the trace the edge started: the parent context rides in the
        # envelope (not AMQP headers), so the whole command — and any span it
        # spawns — hangs under the originating gateway span.
        parent = extract_trace_context(envelope)
        outcome = 'success'
        # RED (rate/errors/duration) is derived from this span by the spanmetrics
        # connector in the core Alloy collector, split by the command.outcome
        # attribute — so no manual count/latency here.
        # The trail spans the handling and the reply, so the record it stores holds the
        # whole command and is keyed by the reply ids the gateway will send.
        async with CommandTrail.open(
            command_data,
            self._executions,
            correlation_id=envelope['id'],
            attempt=attempt,
        ):
            with _tracer.start_as_current_span(
                'command.handle',
                context=parent,
                record_exception=False,
                set_status_on_exception=False,
            ) as span:
                try:
                    answers = await self._command_handler.handle(command_data, on_match=on_match)
                    messages = [await VoiceNote.for_status(answer) for answer in answers or []]
                except _HandedOffError:
                    outcome = 'handed_off'
                    await self._move_to_lane(envelope)
                except ExternalServiceError as error:
                    outcome = 'external_error'
                    span.set_status(StatusCode.ERROR, type(error).__name__)
                    if await self._retries.route(envelope, error, attempt):
                        return
                    await self._publish_reply(
                        envelope, [Reply.to(command_data).text(error.user_message)]
                    )
                except BotError as error:
                    outcome = 'bot_error'
                    await self._publish_reply(
                        envelope, [Reply.to(command_data).text(error.user_message)]
                    )
                # Anything else escaped the consume callback: aio_pika rejected the message
                # without requeue, the user got no reply, and the span still said success.
                except Exception as error:
                    outcome = 'unexpected_error'
                    # Only the type: an httpx message carries the URL, query secrets and all
                    # (the Telegram token leak, PR #204). Sentry gets the full exception.
                    span.set_status(StatusCode.ERROR, type(error).__name__)
                    logger.exception('command_unexpected_error')
                    await self._publish_reply(
                        envelope, [Reply.to(command_data).text(self.UNEXPECTED_ERROR_MESSAGE)]
                    )
                else:
                    await self._publish_reply(envelope, messages)
                finally:
                    span.set_attribute('command.outcome', outcome)

    @staticmethod
    async def _hand_off_exclusive(command: Command, command_data: CommandData) -> None:
        if command.is_exclusive(command_data):
            raise _HandedOffError

    async def _move_to_lane(self, envelope: dict[str, Any]) -> None:
        # Published with a confirm before the ack, as a retry is. Not marked answered, so
        # the lane's run gets past the inbox. The lane re-runs the whole envelope, agent
        # mapping included: a matched text would lose the batch prefix.
        moved = json.dumps({**envelope, 'handed_off_at': time.time()}).encode()
        await self._broker.publish(
            DEFAULT_EXCHANGE, self.EXCLUSIVE_QUEUE, moved, correlation_id=envelope['id']
        )

    async def _publish_reply(self, envelope: dict[str, Any], messages: list[BotMessage]) -> None:
        # Only WhatsApp needs a thumbnail sent: Baileys can't draw one on the edge.
        for message in messages:
            await VideoThumbnail.attach(message)
        reply, body = await ReplyCeiling.encode(envelope['id'], messages, self._media_links)
        await self._broker.publish(
            EVENTS_EXCHANGE, WHATSAPP_REPLY_KEY, body, correlation_id=envelope['id']
        )
        for payload in reply['messages']:
            content = payload['content']
            summary = content.get('text') or content.get('caption') or content['type']
            CommandTrail.remember(payload.get('message_id'), summary)
        # Marked only once the final reply is out: a crash before this line lets the
        # redelivery run again, and a scheduled retry never reaches here.
        await self._delivery.mark_answered(envelope)
