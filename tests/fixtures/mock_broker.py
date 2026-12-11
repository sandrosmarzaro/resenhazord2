import asyncio

from bot.ports.broker_port import Delivery, DeliveryRejectedError, MessageHandler


class MockBrokerPort:
    def __init__(self) -> None:
        self.published: list[tuple[str, str, bytes]] = []
        self.correlation_ids: list[str | None] = []
        self.rejected: list[tuple[str, bytes]] = []
        self.connected_urls: list[str] = []
        self.rpc_calls: list[tuple[str, str, bytes]] = []
        self.rpc_response: bytes = b'{}'
        self.rpc_never_replies = False
        self._handlers: dict[str, MessageHandler] = {}

    async def connect(self, url: str) -> None:
        self.connected_urls.append(url)

    async def rpc_call(self, exchange: str, routing_key: str, body: bytes) -> bytes:
        self.rpc_calls.append((exchange, routing_key, body))
        if self.rpc_never_replies:
            await asyncio.Event().wait()
        return self.rpc_response

    async def publish(
        self, exchange: str, routing_key: str, body: bytes, correlation_id: str | None = None
    ) -> None:
        self.published.append((exchange, routing_key, body))
        self.correlation_ids.append(correlation_id)

    async def consume(self, queue: str, handler: MessageHandler) -> None:
        self._handlers[queue] = handler

    async def close(self) -> None:
        return None

    async def deliver(self, queue: str, body: bytes, attempt: int = 1) -> None:
        try:
            await self._handlers[queue](Delivery(body, attempt))
        except DeliveryRejectedError:
            self.rejected.append((queue, body))
