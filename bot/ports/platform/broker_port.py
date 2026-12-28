from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Delivery:
    body: bytes


MessageHandler = Callable[[Delivery], Awaitable[None]]


class BrokerPort(Protocol):
    # The default exchange routes by queue name (ADR 0017).
    async def publish(
        self, exchange: str, routing_key: str, body: bytes, correlation_id: str | None = None
    ) -> None: ...

    # prefetch caps the deliveries the handler holds at once; omitted, the adapter's default.
    async def consume(self, queue: str, handler: MessageHandler, prefetch: int = ...) -> None: ...


class RpcPort(Protocol):
    async def call(self, exchange: str, routing_key: str, body: bytes) -> bytes: ...
