import asyncio
import json
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, ClassVar, Self

import aio_pika
from aio_pika.abc import AbstractChannel, AbstractIncomingMessage

from bot.data.platform.broker_topology import COMMANDS_QUEUE, DEAD_LETTER_QUEUE


class LetterAction(StrEnum):
    REPLAY = 'replay'
    DELETE = 'delete'


@dataclass(frozen=True)
class DeadLetter:
    """A command that failed every attempt. Its media stays in the queue."""

    id: str
    chat: str
    text: str
    failed_at: datetime | None
    # The name the person had on WhatsApp when they sent it.
    sender: str | None = None
    chat_name: str | None = None

    @classmethod
    def of(cls, message: AbstractIncomingMessage) -> Self:
        envelope = json.loads(message.body)
        data = envelope['data']
        failed_at = cls._failed_at(message)
        # Before v2.29.0 nothing dated a parked command, but the exclusive lane's kept this.
        if failed_at is None and (handed_off_at := envelope.get('handed_off_at')):
            failed_at = datetime.fromtimestamp(handed_off_at, UTC)
        return cls(
            envelope['id'],
            data['jid'],
            data.get('text') or '',
            failed_at,
            data.get('push_name') or None,
        )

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

    async def settle(self, actions: Mapping[str, LetterAction]) -> int:
        """Replay or delete each command by its id. Returns how many were still there."""

        async def act(channel: AbstractChannel) -> int:
            queue = await channel.get_queue(DEAD_LETTER_QUEUE)
            left = dict(actions)
            while left and (message := await queue.get(fail=False)):
                envelope = json.loads(message.body)
                action = left.pop(envelope['id'], None)
                if action is None:
                    continue
                if action is LetterAction.REPLAY:
                    await self._replay(channel, envelope)
                await message.ack()
            return len(actions) - len(left)

        return await self._with_channel(act)

    @staticmethod
    async def _replay(channel: AbstractChannel, envelope: dict[str, Any]) -> None:
        # Back to attempt 1: the ladder starts over.
        body = json.dumps({**envelope, 'replayed': True, 'attempt': 1}).encode()
        again = aio_pika.Message(body, delivery_mode=aio_pika.DeliveryMode.PERSISTENT)
        await channel.default_exchange.publish(again, routing_key=COMMANDS_QUEUE)

    async def _with_channel[T](self, action: Callable[[AbstractChannel], Awaitable[T]]) -> T:
        # Unacked gets go back to the queue, in order, when the channel closes.
        async with (
            self._reading,
            await aio_pika.connect(self._url) as connection,
            # Raising on a return: a replay no queue took must not be acked off the DLQ.
            connection.channel(publisher_confirms=True, on_return_raises=True) as channel,
        ):
            return await action(channel)
