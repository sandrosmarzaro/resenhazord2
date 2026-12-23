from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Delivery:
    body: bytes


MessageHandler = Callable[[Delivery], Awaitable[None]]
RpcHandler = Callable[[bytes], Awaitable[bytes]]


class BrokerPort(Protocol):
    async def connect(self, url: str) -> None: ...

    # The default exchange ('') routes by queue name (ADR 0017). The correlation id rides
    # as a message property, so the consumer can log it without parsing the body.
    async def publish(
        self, exchange: str, routing_key: str, body: bytes, correlation_id: str | None = None
    ) -> None: ...

    # prefetch caps the deliveries the handler holds at once; omitted, the adapter's default.
    async def consume(self, queue: str, handler: MessageHandler, prefetch: int = ...) -> None: ...

    async def rpc_call(self, exchange: str, routing_key: str, body: bytes) -> bytes: ...

    async def close(self) -> None: ...
