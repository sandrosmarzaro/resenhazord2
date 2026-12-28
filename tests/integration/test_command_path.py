import asyncio
import json

import pytest

from bot.adapters.broker.command_consumer import CommandConsumer
from bot.data.platform.broker_topology import (
    COMMANDS_EXCHANGE,
    REPLIES_QUORUM_QUEUE,
    WHATSAPP_COMMAND_KEY,
)
from bot.domain.models.contents.message import BotMessage
from bot.domain.models.contents.text_content import TextContent
from bot.infrastructure.broker.broker import RabbitBroker
from bot.infrastructure.bug_report.execution_store import ExecutionStore
from bot.ports.platform.broker_port import Delivery


class TestCommandPathOverBroker:
    @pytest.mark.anyio
    async def test_command_round_trips_to_a_published_reply(self, rabbitmq_url, mocker):
        handler = mocker.AsyncMock()
        handler.handle.return_value = [BotMessage(jid='g@g.us', content=TextContent('pong'))]

        broker = RabbitBroker()
        await broker.connect(rabbitmq_url)
        await CommandConsumer(broker.messages, handler, ExecutionStore(None)).start()

        replies: list[bytes] = []
        replied = asyncio.Event()

        async def capture(delivery: Delivery) -> None:
            replies.append(delivery.body)
            replied.set()

        await broker.messages.consume(REPLIES_QUORUM_QUEUE, capture)

        envelope = {'id': 'corr-1', 'data': {'text': 'ping', 'jid': 'g@g.us', 'sender_jid': 'u@s'}}
        await broker.messages.publish(
            COMMANDS_EXCHANGE, WHATSAPP_COMMAND_KEY, json.dumps(envelope).encode()
        )

        async with asyncio.timeout(10):
            await replied.wait()
        await broker.close()

        reply = json.loads(replies[0])
        assert reply['id'] == 'corr-1'
        assert reply['messages'][0]['content']['text'] == 'pong'
