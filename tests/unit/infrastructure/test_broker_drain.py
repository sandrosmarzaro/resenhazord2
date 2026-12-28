import asyncio

import pytest
from aio_pika.exceptions import AMQPError, ChannelInvalidStateError

from bot.infrastructure.broker.broker import RabbitBroker
from bot.infrastructure.broker.broker_links import BrokerLinks
from bot.infrastructure.broker.broker_messages import BrokerMessages
from bot.infrastructure.broker.broker_topology import BrokerTopology
from bot.infrastructure.broker.in_flight import InFlight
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


class TestStopConsumingWithFailures:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.fixture
    def links(self, mocker):
        return mocker.create_autospec(BrokerLinks, instance=True, topology=BrokerTopology())

    @pytest.fixture
    async def consuming(self, mocker, links):
        """Consumes one queue for each of these answers to its cancel."""

        async def consuming(*answers):
            queues = [mocker.AsyncMock(cancel=mocker.AsyncMock(side_effect=a)) for a in answers]
            messages = BrokerMessages(links)
            for queue in queues:
                links.new_channel.return_value.declare_queue.return_value = queue
                await messages.consume('commands', mocker.AsyncMock())
            return messages, queues

        return consuming

    @pytest.mark.anyio
    async def test_one_failure_still_stops_the_others_and_drains(self, consuming, mocker):
        messages, queues = await consuming(AMQPError('gone'), None)
        drained = mocker.patch.object(InFlight, 'drained', mocker.AsyncMock())

        await messages.stop_consuming()

        queues[1].cancel.assert_awaited_once_with(mocker.ANY)
        drained.assert_awaited_once_with()

    @pytest.mark.anyio
    async def test_a_broker_that_never_answers_does_not_hold_the_shutdown(self, consuming, mocker):
        mocker.patch.object(BrokerMessages, 'CANCEL_SECONDS', 0)

        answer = asyncio.Event()
        answered = asyncio.Event()

        async def never(_tag):
            await answer.wait()
            answered.set()

        messages, _ = await consuming(never)

        async with asyncio.timeout(2):
            await messages.stop_consuming()
            # Given up on, but not cancelled, which would close the channel.
            answer.set()
            await answered.wait()

    @pytest.mark.anyio
    async def test_without_a_broker_it_does_not_wait_for_what_nobody_can_ack(
        self, consuming, mocker
    ):
        messages, _ = await consuming(ChannelInvalidStateError('closed'))
        drained = mocker.patch.object(InFlight, 'drained', mocker.AsyncMock())

        await messages.stop_consuming()

        drained.assert_not_awaited()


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
