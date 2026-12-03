import asyncio
import json

import pytest

from bot.adapters.broker.command_consumer import CommandConsumer
from bot.data.broker_topology import DEFAULT_EXCHANGE, REPLIES_QUORUM_QUEUE
from bot.domain.models.contents.text_content import TextContent
from bot.domain.models.message import BotMessage
from bot.infrastructure.broker import RabbitBroker
from bot.ports.broker_port import Delivery


class TestCommandPathOverBroker:
    @pytest.mark.anyio
    # A gateway from before the migrate step publishes to the classic queue, which the core drains.
    @pytest.mark.parametrize(
        'queue', [CommandConsumer.COMMANDS_QUEUE, CommandConsumer.LEGACY_COMMANDS_QUEUE]
    )
    async def test_command_round_trips_to_a_published_reply(self, rabbitmq_url, mocker, queue):
        handler = mocker.AsyncMock()
        handler.handle.return_value = [BotMessage(jid='g@g.us', content=TextContent('pong'))]

        broker = RabbitBroker()
        await broker.connect(rabbitmq_url)
        await CommandConsumer(broker, handler).start()

        replies: list[bytes] = []
        replied = asyncio.Event()

        async def capture(delivery: Delivery) -> None:
            replies.append(delivery.body)
            replied.set()

        await broker.consume(REPLIES_QUORUM_QUEUE, capture)

        envelope = {'id': 'corr-1', 'data': {'text': 'ping', 'jid': 'g@g.us', 'sender_jid': 'u@s'}}
        await broker.publish(DEFAULT_EXCHANGE, queue, json.dumps(envelope).encode())

        async with asyncio.timeout(10):
            await replied.wait()
        await broker.close()

        reply = json.loads(replies[0])
        assert reply['id'] == 'corr-1'
        assert reply['messages'][0]['content']['text'] == 'pong'
