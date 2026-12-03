import asyncio
import json
import time
from contextlib import AsyncExitStack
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
from bot.application.command_handler import CommandHandler
from bot.data.broker_topology import (
    COMMANDS_QUEUE,
    DEAD_LETTER_QUEUE,
    DEFAULT_EXCHANGE,
    LEGACY_COMMANDS_QUEUE,
    REPLIES_QUORUM_QUEUE,
)
from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.exceptions import BotError, ExternalServiceError
from bot.domain.models.command_data import CommandData
from bot.domain.models.message import BotMessage
from bot.domain.services.video_thumbnail import VideoThumbnail
from bot.infrastructure.command_trail import CommandTrail
from bot.infrastructure.media_links import MediaLinks
from bot.infrastructure.metrics import record_lane_wait, track_in_flight
from bot.infrastructure.trace_propagation import extract_trace_context
from bot.ports.broker_port import BrokerPort, Delivery
from bot.ports.command_inbox_port import CommandInboxPort

logger = structlog.get_logger()
_tracer = trace.get_tracer(__name__)


class CommandConsumer:
    COMMANDS_QUEUE = COMMANDS_QUEUE
    LEGACY_COMMANDS_QUEUE = LEGACY_COMMANDS_QUEUE
    DLQ_QUEUE = DEAD_LETTER_QUEUE
    # By name for the quorum queue's delivery limit (ADR 0004): reply.whatsapp is still
    # bound to the classic replies until the contract step.
    REPLIES_QUEUE = REPLIES_QUORUM_QUEUE
    MAX_ATTEMPTS: ClassVar[int] = RetryRouter.MAX_ATTEMPTS
    DOWNLOAD_MAX_ATTEMPTS: ClassVar[int] = RetryRouter.DOWNLOAD_MAX_ATTEMPTS
    MS_PER_SECOND: ClassVar[int] = 1000
    UNEXPECTED_ERROR_MESSAGE: ClassVar[str] = 'Ocorreu um erro ao executar o comando.'

    def __init__(
        self,
        broker: BrokerPort,
        command_handler: CommandHandler,
        inbox: CommandInboxPort | None = None,
        media_links: MediaLinks | None = None,
    ) -> None:
        self._broker = broker
        self._media_links = media_links
        self._command_handler = command_handler
        self._delivery = DeliveryGuard(inbox)
        self._retries = RetryRouter(broker, self.DLQ_QUEUE)
        self._exclusive_lane = asyncio.Lock()

    async def start(self) -> None:
        # The broker declared the replies, retry ladder and DLQ queues at connect (ADR 0017).
        # A rejected command waits in the ladder step for its attempt, then dead-letters
        # back to the quorum queue; the DLQ is terminal (ADR 0004). The classic commands
        # queue is drained into the quorum one, so every command runs under the ladder.
        await self._broker.consume(self.LEGACY_COMMANDS_QUEUE, self._forward)
        await self._broker.consume(self.COMMANDS_QUEUE, self._handle)

    async def _forward(self, delivery: Delivery) -> None:
        await self._broker.publish(DEFAULT_EXCHANGE, self.COMMANDS_QUEUE, delivery.body)

    async def _handle(self, delivery: Delivery) -> None:
        # A fresh Sentry isolation scope per message: set_tag mutates the scope object,
        # which the consume tasks share by reference, so the last command's tags used to
        # stamp later, unrelated events (e.g. the deploy shutdown error).
        track_in_flight(1)
        try:
            with sentry_sdk.isolation_scope():
                # The lane, once entered, is held until the reply is published:
                # serializing a media reply is the memory peak, not running the command.
                async with AsyncExitStack() as lane:
                    await self._process(json.loads(delivery.body), delivery.attempt, lane)
        finally:
            track_in_flight(-1)

    async def _process(self, envelope: dict[str, Any], attempt: int, lane: AsyncExitStack) -> None:
        command_data = CommandEnvelope.to_command_data(envelope['data'])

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

        with self._delivery.claim(envelope) as claimed:
            if not claimed:
                logger.info('command_duplicate_skipped')
                return
            await self._answer(envelope, command_data, attempt, lane)

    async def _answer(
        self,
        envelope: dict[str, Any],
        command_data: CommandData,
        attempt: int,
        lane: AsyncExitStack,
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
        # attribute — so no manual count/latency here. A retry leaves the span by raising
        # DeliveryRejectedError, which must not replace the status set below.
        # The trail spans the handling and the reply, so the record it stores holds the
        # whole command and is keyed by the reply ids the gateway will send.
        async with CommandTrail.open(
            command_data,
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
                    messages = await self._command_handler.handle(
                        command_data, on_match=partial(self._enter_lane, lane)
                    )
                except ExternalServiceError as error:
                    outcome = 'external_error'
                    span.set_status(StatusCode.ERROR, type(error).__name__)
                    await self._retries.route(envelope, error, attempt)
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
                    # Only WhatsApp needs a thumbnail sent: Baileys can't draw one on the edge.
                    replies = messages or []
                    for message in replies:
                        await VideoThumbnail.attach(message)
                    await self._publish_reply(envelope, replies)
                finally:
                    span.set_attribute('command.outcome', outcome)

    async def _enter_lane(
        self, lane: AsyncExitStack, command: Command, command_data: CommandData
    ) -> None:
        if not command.is_exclusive(command_data):
            return
        queued_at = time.monotonic()
        await lane.enter_async_context(self._exclusive_lane)
        record_lane_wait((time.monotonic() - queued_at) * self.MS_PER_SECOND)

    async def _publish_reply(self, envelope: dict[str, Any], messages: list[BotMessage]) -> None:
        reply, body = await ReplyCeiling.encode(envelope['id'], messages, self._media_links)
        await self._broker.publish(
            DEFAULT_EXCHANGE, self.REPLIES_QUEUE, body, correlation_id=envelope['id']
        )
        for payload in reply['messages']:
            content = payload['content']
            summary = content.get('text') or content.get('caption') or content['type']
            CommandTrail.remember(payload.get('message_id'), summary)
        # Marked only once the final reply is out: a crash before this line lets the
        # redelivery run again, and a scheduled retry never reaches here.
        await self._delivery.mark_answered(envelope)
