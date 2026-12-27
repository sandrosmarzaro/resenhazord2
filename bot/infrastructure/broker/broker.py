import asyncio
import uuid
from datetime import UTC, datetime
from typing import ClassVar

import aio_pika
import structlog

from bot.infrastructure.broker.broker_topology import BrokerTopology
from bot.infrastructure.broker.in_flight import InFlight
from bot.infrastructure.broker.rpc import cancel_consumer, resolve
from bot.ports.platform.broker_port import Delivery, MessageHandler, RpcHandler

logger = structlog.get_logger()


class BrokerConnectionError(Exception):
    """Raised when the broker connection cannot be established."""


class RabbitBroker:
    PREFETCH_COUNT = 4
    DRAIN_GRACE_SECONDS = 20.0
    RPC_CLEANUP_SECONDS = 5.0
    BROKER_GONE_ERRORS: ClassVar[tuple[type[Exception], ...]] = (
        aio_pika.exceptions.AMQPError,
        aio_pika.exceptions.ChannelInvalidStateError,
    )

    def __init__(self, topology: BrokerTopology = BrokerTopology()) -> None:
        self._topology = topology
        self._publish_connection: aio_pika.abc.AbstractRobustConnection | None = None
        self._consume_connection: aio_pika.abc.AbstractRobustConnection | None = None
        self._publish_channel: aio_pika.abc.AbstractRobustChannel | None = None
        self._consume_channel: aio_pika.abc.AbstractRobustChannel | None = None
        self._consumers: list[tuple[aio_pika.abc.AbstractQueue, str]] = []
        self._in_flight = InFlight()

    async def connect(self, url: str) -> None:
        try:
            # On a shared connection, a publish made while consuming never gets its confirm.
            self._publish_connection = await aio_pika.connect_robust(url)
            self._consume_connection = await aio_pika.connect_robust(url)
            # initialize() and not an await, whose annotation drops the robust type.
            self._publish_channel = self._publish_connection.channel(publisher_confirms=True)
            await self._publish_channel.initialize()
            self._consume_channel = self._consume_connection.channel()
            await self._consume_channel.initialize()
            await self._consume_channel.set_qos(prefetch_count=self.PREFETCH_COUNT)
            # Only here: a declare made while consuming wedges the next publish.
            await self._topology.declare(self._publish_channel)
        except (OSError, aio_pika.exceptions.AMQPError) as error:
            raise BrokerConnectionError(str(error)) from error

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
        await self._publish(exchange, routing_key, message)

    async def consume(
        self, queue: str, handler: MessageHandler, prefetch: int = PREFETCH_COUNT
    ) -> None:
        # A channel per consumer, because the prefetch belongs to the channel (#595).
        channel = self._active(self._consume_connection).channel()
        await channel.initialize()
        await channel.set_qos(prefetch_count=prefetch)
        arguments = self._topology.arguments(queue)
        declared = await channel.declare_queue(queue, durable=True, arguments=arguments)
        tag = await declared.consume(self._make_callback(handler))
        self._consumers.append((declared, tag))

    async def rpc_call(self, exchange: str, routing_key: str, body: bytes) -> bytes:
        """Ask and wait for the answer. The caller owns the deadline (ADR 0003)."""
        channel = self._active(self._consume_channel)
        # robust=False, or a reconnect would redeclare the queue of every finished call.
        callback_queue = await channel.declare_queue(exclusive=True, auto_delete=True, robust=False)
        correlation_id = str(uuid.uuid4())
        future: asyncio.Future[bytes] = asyncio.get_event_loop().create_future()
        consumer_tag = await callback_queue.consume(resolve(future, correlation_id))
        request = aio_pika.Message(
            body,
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            correlation_id=correlation_id,
            reply_to=callback_queue.name,
        )
        try:
            await self._publish(exchange, routing_key, request)
            return await future
        finally:
            await cancel_consumer(callback_queue, consumer_tag, self.RPC_CLEANUP_SECONDS)

    async def rpc_respond(self, queue: str, handler: RpcHandler) -> None:
        declared = await self._active(self._consume_channel).declare_queue(queue, durable=True)
        await declared.consume(self._make_rpc_callback(handler))

    async def stop_consuming(self) -> None:
        """Take no new message and wait a while for the ones being handled."""
        try:
            for queue, tag in self._consumers:
                await queue.cancel(tag)
        except self.BROKER_GONE_ERRORS as error:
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

    async def close(self) -> None:
        await self.stop_consuming()
        for connection in (self._publish_connection, self._consume_connection):
            if connection:
                await connection.close()
        self._publish_connection = None
        self._consume_connection = None
        self._publish_channel = None
        self._consume_channel = None

    async def _publish(self, exchange: str, routing_key: str, message: aio_pika.Message) -> None:
        # ensure=False: a declare made while consuming wedges the publish.
        channel = self._active(self._publish_channel)
        target = await channel.get_exchange(exchange, ensure=False)
        await target.publish(message, routing_key=routing_key)

    @staticmethod
    def _active[Link](link: Link | None) -> Link:
        if link is None:
            message = 'Broker channel not connected; call connect() first'
            raise RuntimeError(message)
        return link

    def _make_callback(self, handler: MessageHandler):
        async def on_message(message: aio_pika.abc.AbstractIncomingMessage) -> None:
            with self._in_flight:
                async with message.process():
                    await handler(Delivery(message.body))

        return on_message

    def _make_rpc_callback(self, handler: RpcHandler):
        async def on_request(message: aio_pika.abc.AbstractIncomingMessage) -> None:
            async with message.process():
                if message.reply_to is None:
                    return
                result = await handler(message.body)
                reply = aio_pika.Message(result, correlation_id=message.correlation_id)
                await self._active(self._publish_channel).default_exchange.publish(
                    reply, routing_key=message.reply_to
                )

        return on_request
