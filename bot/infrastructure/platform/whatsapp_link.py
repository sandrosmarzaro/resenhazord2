from datetime import UTC, datetime
from typing import ClassVar

import aio_pika
from redis.asyncio import Redis

from bot.data.platform.broker_topology import COMMANDS_EXCHANGE, WHATSAPP_REPAIR_KEY
from bot.domain.models.chats.link_state import LinkState, LinkStatus


class WhatsAppLink:
    """The gateway's pairing: what it told last, and asking it to pair again."""

    # WhatsApp drops a code that nobody typed in about this long.
    PAIRING_SECONDS: ClassVar[int] = 180
    _STATE_KEY: ClassVar[str] = 'whatsapp_link'
    _PAIRING_KEY: ClassVar[str] = 'whatsapp_link_pairing'

    def __init__(self, redis: Redis, rabbitmq_url: str) -> None:
        self._redis = redis
        self._url = rabbitmq_url

    async def read(self) -> LinkState:
        # While it lasts, the pairing covers the lost state it came from.
        return await self._stored(self._PAIRING_KEY) or await self._told()

    async def record(self, state: LinkState) -> None:
        if state.status is LinkStatus.PAIRING:
            await self._redis.set(
                self._PAIRING_KEY, state.model_dump_json(), ex=self.PAIRING_SECONDS
            )
            return
        # At once, or a repair asked in between would lose its reservation.
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.set(self._STATE_KEY, state.model_dump_json())
            pipe.delete(self._PAIRING_KEY)
            await pipe.execute()

    async def repair(self) -> bool:
        """Ask for a new pairing, which erases the old one. False unless the session is lost."""
        if (await self._told()).status is not LinkStatus.LOST:
            return False
        asked = LinkState(status=LinkStatus.PAIRING, since=datetime.now(UTC))
        first = await self._redis.set(
            self._PAIRING_KEY, asked.model_dump_json(), nx=True, ex=self.PAIRING_SECONDS
        )
        if not first:
            return False
        try:
            await self._publish()
        except BaseException:
            await self._redis.delete(self._PAIRING_KEY)
            raise
        return True

    async def _told(self) -> LinkState:
        return await self._stored(self._STATE_KEY) or LinkState()

    async def _stored(self, key: str) -> LinkState | None:
        stored = await self._redis.get(key)
        return LinkState.model_validate_json(stored) if stored else None

    async def _publish(self) -> None:
        async with (
            await aio_pika.connect(self._url) as connection,
            connection.channel(publisher_confirms=True, on_return_raises=True) as channel,
        ):
            exchange = await channel.get_exchange(COMMANDS_EXCHANGE)
            await exchange.publish(aio_pika.Message(b'{}'), routing_key=WHATSAPP_REPAIR_KEY)
