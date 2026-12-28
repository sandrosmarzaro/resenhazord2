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
        try:
            for queue, tag in self._consumers:
                await queue.cancel(tag)
        except (
            aio_pika.exceptions.AMQPError,
            aio_pika.exceptions.ChannelInvalidStateError,
        ) as error:
            # The edge redeploys in parallel, and nothing can be acked without a broker.
            logger.warning('graceful_drain_skipped', error=str(error))
            self._consumers.clear()
            return
        self._consumers.clear()
        try:
            async with asyncio.timeout(self.DRAIN_GRACE_SECONDS):
                await self._in_flight.drained()
        except TimeoutError:
            logger.warning('graceful_drain_timeout', in_flight=self._in_flight.count)

    def _make_callback(self, handler: MessageHandler):
        async def on_message(message: aio_pika.abc.AbstractIncomingMessage) -> None:
            with self._in_flight:
                async with message.process():
                    await handler(Delivery(message.body))

        return on_message
