import asyncio
import uuid
from typing import ClassVar

import aio_pika
import structlog

from bot.infrastructure.broker.broker_links import BrokerLinks, publish_on

logger = structlog.get_logger()


class BrokerRpc:
    CLEANUP_SECONDS: ClassVar[float] = 5.0
    # Auto-delete only counts from the first consumer, which a cancelled call never has.
    UNUSED_QUEUE_MILLISECONDS: ClassVar[int] = 60_000

    def __init__(self, links: BrokerLinks) -> None:
        self._links = links

    async def call(self, exchange: str, routing_key: str, body: bytes) -> bytes:
        """Ask and wait for the answer. The caller owns the deadline (ADR 0003)."""
        channel = self._links.consuming
        # robust=False, or a reconnect would redeclare the queue of every finished call.
        callback_queue = await channel.declare_queue(
            exclusive=True,
            auto_delete=True,
            robust=False,
            arguments={'x-expires': self.UNUSED_QUEUE_MILLISECONDS},
        )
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
            await publish_on(self._links.publishing, exchange, routing_key, request)
            return await future
        finally:
            await cancel_consumer(callback_queue, consumer_tag, self.CLEANUP_SECONDS)


def resolve(future: asyncio.Future[bytes], correlation_id: str):
    async def on_response(message: aio_pika.abc.AbstractIncomingMessage) -> None:
        async with message.process():
            if message.correlation_id == correlation_id and not future.done():
                future.set_result(message.body)

    return on_response


async def cancel_consumer(queue: aio_pika.abc.AbstractQueue, tag: str, seconds: float) -> None:
    """Stop a finished call's consumer, giving up when the broker doesn't answer."""
    try:
        async with asyncio.timeout(seconds):
            # Cancelling the cancel itself would make aiormq close the shared channel.
            await asyncio.shield(queue.cancel(tag))
    except TimeoutError:
        logger.warning('rpc_cleanup_timeout', queue=queue.name)
