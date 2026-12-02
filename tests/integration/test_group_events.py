import asyncio
import json

import pytest

from bot.adapters.broker.group_event_consumer import GroupEventConsumer
from bot.data.broker_topology import DEFAULT_EXCHANGE, EVENTS_EXCHANGE
from bot.infrastructure.broker import RabbitBroker


class TestGroupEventsOverBroker:
    @pytest.mark.anyio
    # A gateway from before the migrate step publishes by queue name.
    @pytest.mark.parametrize(
        ('exchange', 'routing_key'),
        [(EVENTS_EXCHANGE, 'group.promote'), (DEFAULT_EXCHANGE, GroupEventConsumer.QUEUE)],
    )
    async def test_consumer_dispatches_published_event(
        self, rabbitmq_url, mocker, exchange, routing_key
    ):
        dispatched = asyncio.Event()
        steal_group = mocker.AsyncMock()
        steal_group.run.side_effect = lambda *_: dispatched.set()

        broker = RabbitBroker()
        await broker.connect(rabbitmq_url)
        await GroupEventConsumer(broker, steal_group, mocker.AsyncMock()).start()

        payload = {'action': 'promote', 'id': 'g@g.us', 'participants': []}
        await broker.publish(exchange, routing_key, json.dumps(payload).encode())

        async with asyncio.timeout(10):
            await dispatched.wait()
        await broker.close()

        steal_group.run.assert_awaited_once_with(payload)
