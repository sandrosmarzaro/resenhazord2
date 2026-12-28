import asyncio

import pytest

from bot.infrastructure.broker.broker import RabbitBroker
from bot.infrastructure.broker.broker_messages import BrokerMessages
from bot.infrastructure.broker.rpc import resolve


class TestStopConsuming:
    @pytest.mark.parametrize('anyio_backend', ['asyncio'])
    @pytest.mark.anyio
    async def test_gives_up_on_a_message_that_never_ends(self, mocker):
        mocker.patch.object(BrokerMessages, 'DRAIN_GRACE_SECONDS', 0)
        warned = mocker.patch('bot.infrastructure.broker.broker_messages.logger.warning')
        broker = RabbitBroker()

        with broker.messages._in_flight:
            await broker.messages.stop_consuming()

        warned.assert_called_once_with('graceful_drain_timeout', in_flight=1)


class TestClose:
    @pytest.mark.parametrize('anyio_backend', ['asyncio'])
    @pytest.mark.anyio
    async def test_a_broker_that_never_connected_has_nothing_to_close(self):
        broker = RabbitBroker()

        await broker.close()

        with pytest.raises(RuntimeError, match='not connected'):
            await broker.messages.publish('', 'queue', b'late')


class TestResolve:
    @pytest.mark.parametrize('anyio_backend', ['asyncio'])
    @pytest.mark.anyio
    async def test_only_the_answer_to_this_call_ends_it(self, mocker):
        future = asyncio.get_running_loop().create_future()
        answers = [
            mocker.MagicMock(correlation_id=call, body=body)
            for call, body in (('other', b'a'), ('mine', b'b'), ('mine', b'late'))
        ]

        for answer in answers:
            await resolve(future, 'mine')(answer)

        assert future.result() == b'b'
