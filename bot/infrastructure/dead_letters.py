import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, ClassVar, Self

import aio_pika
from aio_pika.abc import AbstractChannel, AbstractIncomingMessage

from bot.data.broker_topology import COMMANDS_QUEUE, DEAD_LETTER_QUEUE


@dataclass(frozen=True)
class DeadLetter:
    """A command that failed every attempt. Its media stays in the queue."""

    id: str
    chat: str
    text: str
    failed_at: datetime | None

    @classmethod
    def of(cls, message: AbstractIncomingMessage) -> Self:
        envelope = json.loads(message.body)
        data = envelope['data']
        return cls(envelope['id'], data['jid'], data.get('text') or '', cls._failed_at(message))

    @staticmethod
    def _failed_at(message: AbstractIncomingMessage) -> datetime | None:
        # RetryRouter parks a command with a new message, dated on publish. A poison one is
        # dead-lettered by the broker, which dates each queue it died in.
        deaths: Any = message.headers.get('x-death') or []
        times = [message.timestamp, *(death['time'] for death in deaths)]
        return max(filter(None, times), default=None)


class DeadLetters:
    """The commands DLQ, for the dlq:replay task and the owner's screen (ADR 0004)."""

    # Each unacked message stays in the broker's memory until the listing ends.
    MAX_LISTED: ClassVar[int] = 100

    def __init__(self, rabbitmq_url: str) -> None:
        self._url = rabbitmq_url
        # A listing holds what it reads, so a second reader would find the queue empty.
        self._reading = asyncio.Lock()

    async def preview(self) -> list[DeadLetter]:
        async def read(channel: AbstractChannel) -> list[DeadLetter]:
            queue = await channel.get_queue(DEAD_LETTER_QUEUE)
            letters: list[DeadLetter] = []
            while len(letters) < self.MAX_LISTED and (message := await queue.get(fail=False)):
                letters.append(DeadLetter.of(message))
            return letters

        return await self._with_channel(read)

    async def replay(self, letter_id: str | None = None) -> int:
        """Send one command back to its queue, or all of them."""

        async def move(channel: AbstractChannel) -> int:
            queue = await channel.get_queue(DEAD_LETTER_QUEUE)
            replayed = 0
            while message := await queue.get(fail=False):
                envelope = json.loads(message.body)
                if letter_id not in {None, envelope['id']}:
                    continue
                # Back to attempt 1: the ladder starts over.
                body = json.dumps({**envelope, 'replayed': True, 'attempt': 1}).encode()
                again = aio_pika.Message(body, delivery_mode=aio_pika.DeliveryMode.PERSISTENT)
                await channel.default_exchange.publish(again, routing_key=COMMANDS_QUEUE)
                await message.ack()
                replayed += 1
                if letter_id:
                    break
            return replayed

        return await self._with_channel(move)

    async def _with_channel[T](self, action: Callable[[AbstractChannel], Awaitable[T]]) -> T:
        # Unacked gets go back to the queue, in order, when the channel closes.
        async with (
            self._reading,
            await aio_pika.connect(self._url) as connection,
            # Raising on a return: a replay no queue took must not be acked off the DLQ.
            connection.channel(publisher_confirms=True, on_return_raises=True) as channel,
        ):
            return await action(channel)
