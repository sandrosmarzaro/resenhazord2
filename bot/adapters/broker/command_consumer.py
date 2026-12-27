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
from bot.adapters.broker.reply_publisher import ReplyPublisher
from bot.adapters.broker.retry_router import RetryRouter
from bot.adapters.whatsapp.voice_note import VoiceNote
from bot.application.commands.command_handler import CommandHandler
from bot.data.platform.broker_topology import (
    COMMANDS_QUEUE,
    DEAD_LETTER_QUEUE,
    DEFAULT_EXCHANGE,
    EXCLUSIVE_COMMANDS_QUEUE,
)
from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.constants import MS_PER_SECOND
from bot.domain.exceptions import BotError, ExternalServiceError
from bot.domain.models.command.command_data import CommandData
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
    # One at a time until the reply is out: serializing the media is the memory peak.
    EXCLUSIVE_PREFETCH: ClassVar[int] = 1
    DLQ_QUEUE = DEAD_LETTER_QUEUE
    MAX_ATTEMPTS: ClassVar[int] = RetryRouter.MAX_ATTEMPTS
    DOWNLOAD_MAX_ATTEMPTS: ClassVar[int] = RetryRouter.DOWNLOAD_MAX_ATTEMPTS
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
        self._by_reference = media_links is not None
        self._command_handler = command_handler
        self._delivery = DeliveryGuard(inbox)
        self._replies = ReplyPublisher(broker, self._delivery, media_links)
        self._retries = RetryRouter(broker, self.DLQ_QUEUE)

    async def start(self) -> None:
        # Its own queue, so one waiting its turn holds no slot of the other consumer (#595).
        await self._broker.consume(self.COMMANDS_QUEUE, partial(self._handle, in_lane=False))
        await self._broker.consume(
            self.EXCLUSIVE_QUEUE,
            partial(self._handle, in_lane=True),
            prefetch=self.EXCLUSIVE_PREFETCH,
        )

    async def _handle(self, delivery: Delivery, *, in_lane: bool) -> None:
        track_in_flight(1)
        try:
            # Without its own scope, a command's tags would stamp later events.
            with sentry_sdk.isolation_scope():
                envelope = json.loads(delivery.body)
                if in_lane:
                    record_lane_wait((time.time() - envelope['handed_off_at']) * MS_PER_SECOND)
                await self._process(envelope, envelope.get('attempt', 1), in_lane=in_lane)
        finally:
            track_in_flight(-1)

    async def _process(self, envelope: dict[str, Any], attempt: int, *, in_lane: bool) -> None:
        command_data = CommandEnvelope.to_command_data(
            envelope['data'], by_reference=self._by_reference
        )

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            correlation_id=envelope['id'],
            jid=command_data.jid,
            sender=command_data.sender_jid,
        )
        sentry_sdk.set_tag('correlation_id', envelope['id'])

        # The lane runs one at a time, and the other consumer may still hold the claim.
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

        parent = extract_trace_context(envelope)
        outcome = 'success'
        # Around the reply too: the trail is saved under the ids of the messages sent.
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
                    await self._replies.publish(
                        envelope, [Reply.to(command_data).text(error.user_message)]
                    )
                except BotError as error:
                    outcome = 'bot_error'
                    await self._replies.publish(
                        envelope, [Reply.to(command_data).text(error.user_message)]
                    )
                # Left to escape, aio_pika would drop the message without a reply.
                except Exception as error:
                    outcome = 'unexpected_error'
                    # Only the type: an httpx message carries the URL and its secrets (#204).
                    span.set_status(StatusCode.ERROR, type(error).__name__)
                    logger.exception('command_unexpected_error')
                    await self._replies.publish(
                        envelope, [Reply.to(command_data).text(self.UNEXPECTED_ERROR_MESSAGE)]
                    )
                else:
                    await self._replies.publish(envelope, messages)
                finally:
                    span.set_attribute('command.outcome', outcome)

    @staticmethod
    async def _hand_off_exclusive(command: Command, command_data: CommandData) -> None:
        if command.is_exclusive(command_data):
            raise _HandedOffError

    async def _move_to_lane(self, envelope: dict[str, Any]) -> None:
        # The whole envelope: sending only the matched text would lose the batch prefix.
        moved = json.dumps({**envelope, 'handed_off_at': time.time()}).encode()
        await self._broker.publish(
            DEFAULT_EXCHANGE, self.EXCLUSIVE_QUEUE, moved, correlation_id=envelope['id']
        )
