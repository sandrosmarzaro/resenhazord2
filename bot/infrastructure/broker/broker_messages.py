import asyncio
from datetime import UTC, datetime
from typing import ClassVar

import aio_pika
import structlog

from bot.infrastructure.broker.broker_links import BrokerLinks, publish_on
from bot.infrastructure.broker.in_flight import InFlight
from bot.ports.platform.broker_port import Delivery, MessageHandler

logger = structlog.get_logger()


class BrokerMessages:
    PREFETCH_COUNT: ClassVar[int] = 4
    CANCEL_SECONDS: ClassVar[float] = 5.0
    DRAIN_GRACE_SECONDS: ClassVar[float] = 20.0

    def __init__(self, links: BrokerLinks) -> None:
        self._links = links
        self._consumers: list[tuple[aio_pika.abc.AbstractQueue, str]] = []
        self._in_flight = InFlight()

    async def publish(
        self, exchange: str, routing_key: str, body: bytes, correlation_id: str | None = None
    ) -> None:
        message = aio_pika.Message(
            body,
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            correlation_id=correlation_id,
            # Dates a command parked in the DLQ, which no queue dead-lettered.
            timestamp=datetime.now(UTC),
        )
        await publish_on(self._links.publishing, exchange, routing_key, message)

    async def consume(
        self, queue: str, handler: MessageHandler, prefetch: int = PREFETCH_COUNT
    ) -> None:
        channel = await self._links.new_channel(prefetch)
        arguments = self._links.topology.arguments(queue)
        declared = await channel.declare_queue(queue, durable=True, arguments=arguments)
        tag = await declared.consume(self._make_callback(handler))
        self._consumers.append((declared, tag))

    async def stop_consuming(self) -> None:
        """Take no new message and wait a while for the ones being handled."""
        consumers, self._consumers = self._consumers, []
        stopped = await asyncio.gather(*(self._cancel(queue, tag) for queue, tag in consumers))
        # The edge redeploys in parallel, and nothing can be acked without a broker.
        if consumers and not any(stopped):
            return
        try:
            async with asyncio.timeout(self.DRAIN_GRACE_SECONDS):
                await self._in_flight.drained()
        except TimeoutError:
            logger.warning('graceful_drain_timeout', in_flight=self._in_flight.count)

    async def _cancel(self, queue: aio_pika.abc.AbstractQueue, tag: str) -> bool:
        try:
            async with asyncio.timeout(self.CANCEL_SECONDS):
                # A cancelled cancel closes the channel the handled messages are acked on.
                await asyncio.shield(queue.cancel(tag))
        except (
            aio_pika.exceptions.AMQPError,
            aio_pika.exceptions.ChannelInvalidStateError,
            TimeoutError,
        ) as error:
            logger.warning('graceful_drain_skipped', queue=queue.name, error=repr(error))
            return False
        return True

    def _make_callback(self, handler: MessageHandler):
        async def on_message(message: aio_pika.abc.AbstractIncomingMessage) -> None:
            with self._in_flight:
                async with message.process():
                    await handler(Delivery(message.body))

        return on_message
