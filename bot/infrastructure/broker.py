import asyncio
import uuid
from typing import ClassVar

import aio_pika
import structlog

from bot.infrastructure.broker_topology import BrokerTopology
from bot.ports.broker_port import Delivery, DeliveryRejectedError, MessageHandler, RpcHandler

logger = structlog.get_logger()


class BrokerConnectionError(Exception):
    """Raised when the broker connection cannot be established."""


class RabbitBroker:
    PREFETCH_COUNT = 4
    DRAIN_GRACE_SECONDS = 20.0
    RPC_CLEANUP_SECONDS = 5.0
    REJECTED: ClassVar[str] = 'rejected'
    # Raised by a consumer cancel once the broker is gone: a forced close, or an RPC
    # timeout on a channel whose transport already died.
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
        self._in_flight = 0
        self._idle = asyncio.Event()
        self._idle.set()

    async def connect(self, url: str) -> None:
        try:
            # Separate connections for publishing and consuming: a confirm-mode publish
            # issued from inside a consume callback never receives its ack on a shared
            # connection (consumer back-pressure stalls the publisher's reader loop).
            self._publish_connection = await aio_pika.connect_robust(url)
            self._consume_connection = await aio_pika.connect_robust(url)
            # initialize() is what awaiting the channel runs; the await's annotation drops
            # the robust type, and rpc_call needs it for declare_queue(robust=False).
            self._publish_channel = self._publish_connection.channel(publisher_confirms=True)
            await self._publish_channel.initialize()
            self._consume_channel = self._consume_connection.channel()
            await self._consume_channel.initialize()
            # Up to four commands run at once, so a slow ,dl no longer holds every chat's
            # reply; exclusive commands (CommandConfig.exclusive) still run one at a time.
            await self._consume_channel.set_qos(prefetch_count=self.PREFETCH_COUNT)
            # Declare the topology once here, never on the publish hot path: a declare RPC
            # issued from inside a consume callback wedges the channel's next
            # publisher-confirm. Publishing assumes every target already exists.
            await self._topology.declare(self._publish_channel)
        except (OSError, aio_pika.exceptions.AMQPError) as error:
            raise BrokerConnectionError(str(error)) from error

    async def publish(
        self, exchange: str, routing_key: str, body: bytes, correlation_id: str | None = None
    ) -> None:
        message = aio_pika.Message(
            body, delivery_mode=aio_pika.DeliveryMode.PERSISTENT, correlation_id=correlation_id
        )
        await self._publish(exchange, routing_key, message)

    async def consume(self, queue: str, handler: MessageHandler) -> None:
        channel = self._active(self._consume_channel)
        arguments = self._topology.arguments(queue)
        declared = await channel.declare_queue(queue, durable=True, arguments=arguments)
        tag = await declared.consume(self._make_callback(queue, handler))
        self._consumers.append((declared, tag))

    async def rpc_call(self, exchange: str, routing_key: str, body: bytes) -> bytes:
        # The caller owns the deadline via `asyncio.timeout(...)`; on cancellation the
        # finally still cancels the consumer, and auto_delete then drops the callback queue.
        # robust=False keeps the robust channel from redeclaring it after a reconnect, so
        # finished calls don't pile up. A call caught by a reconnect loses its reply and
        # ends at the caller's timeout, like any other lost reply (ADR 0003).
        channel = self._active(self._consume_channel)
        callback_queue = await channel.declare_queue(exclusive=True, auto_delete=True, robust=False)
        correlation_id = str(uuid.uuid4())
        future: asyncio.Future[bytes] = asyncio.get_event_loop().create_future()
        consumer_tag = await callback_queue.consume(self._rpc_response(correlation_id, future))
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
            await self._cancel_rpc_consumer(callback_queue, consumer_tag)

    async def rpc_respond(self, queue: str, handler: RpcHandler) -> None:
        declared = await self._active(self._consume_channel).declare_queue(queue, durable=True)
        await declared.consume(self._make_rpc_callback(handler))

    async def stop_consuming(self) -> None:
        # Cancel consumers so no new message is delivered, then wait (bounded) for the
        # in-flight one to finish and ack — best-effort graceful drain on redeploy (§7).
        try:
            for queue, tag in self._consumers:
                await queue.cancel(tag)
        except self.BROKER_GONE_ERRORS as error:
            # The broker is already gone (the edge redeploys it in parallel with the core):
            # nothing can be delivered, and an in-flight message can no longer be acked.
            logger.warning('graceful_drain_skipped', error=str(error))
            self._consumers.clear()
            return
        self._consumers.clear()
        try:
            async with asyncio.timeout(self.DRAIN_GRACE_SECONDS):
                await self._idle.wait()
        except TimeoutError:
            logger.warning('graceful_drain_timeout', in_flight=self._in_flight)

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
        # ensure=False builds the exchange locally: connect declared it, and a declare RPC
        # here would wedge a publish made from inside a consume callback.
        channel = self._active(self._publish_channel)
        target = await channel.get_exchange(exchange, ensure=False)
        await target.publish(message, routing_key=routing_key)

    async def _cancel_rpc_consumer(self, queue: aio_pika.abc.AbstractQueue, tag: str) -> None:
        # A wedged broker can hold the cancel forever (waiting for a reconnect or the
        # CancelOk), past the deadline the caller set. Bound it, and swallow its timeout
        # so the caller gets its own result or error. The shield stops waiting without
        # cancelling the cancel: aiormq answers a cancelled RPC by closing the shared
        # consume channel, and blocks on the connection's write queue while doing so.
        try:
            async with asyncio.timeout(self.RPC_CLEANUP_SECONDS):
                await asyncio.shield(queue.cancel(tag))
        except TimeoutError:
            logger.warning('rpc_cleanup_timeout', queue=queue.name)

    @staticmethod
    def _active(
        channel: aio_pika.abc.AbstractRobustChannel | None,
    ) -> aio_pika.abc.AbstractRobustChannel:
        if channel is None:
            message = 'Broker channel not connected; call connect() first'
            raise RuntimeError(message)
        return channel

    def _make_callback(self, queue: str, handler: MessageHandler):
        async def on_message(message: aio_pika.abc.AbstractIncomingMessage) -> None:
            self._in_flight += 1
            self._idle.clear()
            try:
                async with message.process():
                    await handler(Delivery(message.body, self._attempt(message, queue)))
            except DeliveryRejectedError:
                # process() already rejected it without requeue.
                logger.debug('delivery_rejected', queue=queue)
            finally:
                self._in_flight -= 1
                if self._in_flight == 0:
                    self._idle.set()

        return on_message

    @classmethod
    def _attempt(cls, message: aio_pika.abc.AbstractIncomingMessage, queue: str) -> int:
        # x-death keeps one entry per (queue, reason) with a count, so this queue's
        # rejections are the attempts already run. A republished body (a DLQ replay)
        # carries no headers and starts over.
        deaths = message.headers.get('x-death')
        if not isinstance(deaths, list):
            return 1
        return 1 + sum(
            death['count']
            for death in deaths
            if isinstance(death, dict)
            and death['queue'] == queue
            and death['reason'] == cls.REJECTED
            and isinstance(death['count'], int)
        )

    @staticmethod
    def _rpc_response(correlation_id: str, future: asyncio.Future[bytes]):
        async def on_response(message: aio_pika.abc.AbstractIncomingMessage) -> None:
            async with message.process():
                if message.correlation_id == correlation_id and not future.done():
                    future.set_result(message.body)

        return on_response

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
