from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Delivery:
    body: bytes
    # Counts this run: 1, plus each time this queue already rejected the message.
    attempt: int = 1


class DeliveryRejectedError(Exception):
    """Rejects the delivery without requeue, so the queue's dead-letter route takes it."""


MessageHandler = Callable[[Delivery], Awaitable[None]]
RpcHandler = Callable[[bytes], Awaitable[bytes]]


class BrokerPort(Protocol):
    async def connect(self, url: str) -> None: ...

    # The default exchange ('') routes by queue name (ADR 0017). The correlation id rides
    # as a message property, so the consumer can log it without parsing the body.
    async def publish(
        self, exchange: str, routing_key: str, body: bytes, correlation_id: str | None = None
    ) -> None: ...

    async def consume(self, queue: str, handler: MessageHandler) -> None: ...

    async def rpc_call(self, exchange: str, routing_key: str, body: bytes) -> bytes: ...

    async def close(self) -> None: ...
