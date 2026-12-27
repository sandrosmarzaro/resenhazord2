import asyncio

import aio_pika
import structlog

logger = structlog.get_logger()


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
