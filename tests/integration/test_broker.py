import asyncio
import contextlib
import itertools
import json
import time
from datetime import UTC, datetime

import aio_pika
import pytest
from aio_pika.robust_queue import RobustQueue
from testcontainers.rabbitmq import RabbitMqContainer

from bot.adapters.broker.retry_router import RetryRouter
from bot.data.platform.broker_topology import (
    COMMANDS_EXCHANGE,
    COMMANDS_QUEUE,
    COMMANDS_QUEUE_ARGUMENTS,
    DEAD_LETTER_QUEUE,
    DEFAULT_EXCHANGE,
    EVENTS_EXCHANGE,
    EXCLUSIVE_COMMANDS_QUEUE,
    REPLIES_DEAD_LETTER_QUEUE,
    REPLIES_QUORUM_QUEUE,
    WHATSAPP_COMMAND_KEY,
    WHATSAPP_REPLY_KEY,
)
from bot.domain.exceptions import ExternalServiceError
from bot.infrastructure.broker.broker import RabbitBroker
from bot.infrastructure.broker.broker_links import BrokerConnectionError
from bot.infrastructure.broker.broker_topology import BrokerTopology
from bot.infrastructure.broker.rpc import BrokerRpc
from bot.ports.platform.broker_port import Delivery
from tests.fixtures.short_ladder import short_ladder

# What the nodes declared before the exchanges existed (ADR 0004): the topology must
# redeclare each queue with exactly these arguments, or the broker answers
# PRECONDITION_FAILED.
LEGACY_QUEUES = {
    'wa_actions': None,
    'wa_rpc': None,
    'group_events': None,
    'commands.dlq': None,
}
# How the gateway publishes a command, and how dlq:replay does. Both must reach the ladder.
COMMAND_ROUTES = [(COMMANDS_EXCHANGE, WHATSAPP_COMMAND_KEY), (DEFAULT_EXCHANGE, COMMANDS_QUEUE)]
BINDINGS = [
    ('resenhazord.commands', 'command.whatsapp', 'commands.quorum'),
    ('resenhazord.commands', 'wa.action.send_message', 'wa_actions'),
    ('resenhazord.commands', 'wa.rpc.group_metadata', 'wa_rpc'),
    ('resenhazord.events', 'group.joined', 'group_events'),
    ('resenhazord.events', 'reply.whatsapp', 'replies.quorum'),
]
RPC_CALLS_BEFORE_RECONNECT = 3


class TestTopology:
    @pytest.mark.anyio
    @pytest.mark.parametrize(('exchange', 'routing_key', 'queue'), BINDINGS)
    async def test_routes_a_routing_key_to_the_queue_an_old_node_reads(
        self, rabbitmq_url, exchange, routing_key, queue
    ):
        broker = RabbitBroker()
        await broker.connect(rabbitmq_url)
        async with await aio_pika.connect(rabbitmq_url) as connection:
            channel = await connection.channel()
            legacy = await channel.get_queue(queue)
            await legacy.purge()

            await broker.messages.publish(exchange, routing_key, b'roteado')

            message = await legacy.get(no_ack=True, timeout=10)
        await broker.close()

        assert message.body == b'roteado'

    @pytest.mark.anyio
    async def test_no_longer_declares_the_classic_replies_queue(self, rabbitmq_url):
        broker = RabbitBroker()
        await broker.connect(rabbitmq_url)
        await broker.close()

        async with await aio_pika.connect(rabbitmq_url) as connection:
            channel = await connection.channel()
            with pytest.raises(aio_pika.exceptions.ChannelNotFoundEntity):
                await channel.get_queue('replies')

    @pytest.mark.anyio
    async def test_redeclares_the_queues_an_old_node_declared(self):
        with RabbitMqContainer('rabbitmq:3.13') as container:
            url = _url(container)
            async with await aio_pika.connect(url) as connection:
                channel = await connection.channel()
                for name, arguments in LEGACY_QUEUES.items():
                    await channel.declare_queue(name, durable=True, arguments=arguments)

            broker = RabbitBroker()
            await broker.connect(url)

            async with await aio_pika.connect(url) as connection:
                channel = await connection.channel()
                for name, arguments in LEGACY_QUEUES.items():
                    await channel.declare_queue(name, durable=True, arguments=arguments)
            await broker.close()


def _url(container: RabbitMqContainer) -> str:
    params = container.get_connection_params()
    return f'amqp://{container.username}:{container.password}@{params.host}:{params.port}/'


class TestRoundTrip:
    @pytest.mark.anyio
    async def test_publishes_and_consumes_a_message(self, rabbitmq_url):
        received = asyncio.Event()
        captured: list[bytes] = []

        async def handler(delivery: Delivery) -> None:
            captured.append(delivery.body)
            received.set()

        broker = RabbitBroker()
        await broker.connect(rabbitmq_url)
        await broker.messages.consume('round_trip', handler)

        await broker.messages.publish(DEFAULT_EXCHANGE, 'round_trip', b'ola mundo')

        async with asyncio.timeout(10):
            await received.wait()
        await broker.close()

        assert captured == [b'ola mundo']

    @pytest.mark.anyio
    async def test_publishes_the_correlation_id_as_a_message_property(self, rabbitmq_url):
        broker = RabbitBroker()
        await broker.connect(rabbitmq_url)
        async with await aio_pika.connect(rabbitmq_url) as connection:
            queue = await (await connection.channel()).declare_queue('tagged', durable=True)

            await broker.messages.publish(
                DEFAULT_EXCHANGE, 'tagged', b'reply', correlation_id='corr-1'
            )

            message = await queue.get(no_ack=True, timeout=10)
        await broker.close()

        assert message.correlation_id == 'corr-1'

    @pytest.mark.anyio
    async def test_dates_the_message(self, rabbitmq_url):
        broker = RabbitBroker()
        await broker.connect(rabbitmq_url)
        before = datetime.now(UTC).replace(microsecond=0)
        async with await aio_pika.connect(rabbitmq_url) as connection:
            queue = await (await connection.channel()).declare_queue('dated', durable=True)

            await broker.messages.publish(DEFAULT_EXCHANGE, 'dated', b'reply')

            message = await queue.get(no_ack=True, timeout=10)
        await broker.close()

        assert message.timestamp is not None
        assert message.timestamp >= before


class TestPublishInsideConsume:
    @pytest.mark.anyio
    async def test_confirmed_publish_from_inside_a_consume_callback(self, rabbitmq_url):
        received = asyncio.Event()
        captured: list[bytes] = []

        broker = RabbitBroker(
            BrokerTopology(queues={'replies_q': {}}, bindings=(), dead_letter_routes={})
        )
        await broker.connect(rabbitmq_url)

        async def relay(_: Delivery) -> None:
            await broker.messages.publish(DEFAULT_EXCHANGE, 'replies_q', b'reply')

        async def collect(delivery: Delivery) -> None:
            captured.append(delivery.body)
            received.set()

        await broker.messages.consume('commands_q', relay)
        await broker.messages.consume('replies_q', collect)

        await broker.messages.publish(DEFAULT_EXCHANGE, 'commands_q', b'command')

        async with asyncio.timeout(10):
            await received.wait()
        await broker.close()

        assert captured == [b'reply']


class TestRpc:
    @pytest.mark.anyio
    async def test_rpc_call_round_trips_through_a_responder(self, rabbitmq_url):
        import json

        async def handle(body: bytes) -> bytes:
            request = json.loads(body)
            return json.dumps({'echo': request['jids']}).encode()

        responder = await respond(rabbitmq_url, 'wa_rpc', handle)

        client = RabbitBroker()
        await client.connect(rabbitmq_url)

        async with asyncio.timeout(10):
            reply = await client.rpc.call(
                COMMANDS_EXCHANGE, 'wa.rpc.on_whatsapp', json.dumps({'jids': ['x@s']}).encode()
            )

        await client.close()
        await responder.close()

        assert json.loads(reply) == {'echo': ['x@s']}

    @pytest.mark.anyio
    async def test_rpc_call_deletes_its_callback_queue_after_the_reply(
        self, rabbitmq_url, rabbitmq_container
    ):
        responder = await respond(rabbitmq_url, 'wa_rpc', _echo)
        client = RabbitBroker()
        await client.connect(rabbitmq_url)
        before = _queues(rabbitmq_container)

        async with asyncio.timeout(10):
            await client.rpc.call(COMMANDS_EXCHANGE, 'wa.rpc.on_whatsapp', b'{}')
        after = _queues(rabbitmq_container)
        await client.close()
        await responder.close()

        assert after == before

    @pytest.mark.anyio
    async def test_rpc_call_deletes_its_callback_queue_when_the_publish_fails(
        self, rabbitmq_url, rabbitmq_container
    ):
        client = RabbitBroker()
        await client.connect(rabbitmq_url)
        before = _queues(rabbitmq_container)

        with pytest.raises(aio_pika.exceptions.AMQPError):
            await client.rpc.call('missing.exchange', 'wa.rpc.on_whatsapp', b'{}')
        after = _queues(rabbitmq_container)
        await client.close()

        assert after == before

    @pytest.mark.anyio
    async def test_a_reconnect_does_not_bring_back_finished_callback_queues(self):
        with RabbitMqContainer('rabbitmq:3.13') as container:
            responder = await respond(_url(container), 'wa_rpc', _echo)
            client = RabbitBroker()
            await client.connect(_url(container))
            async with asyncio.timeout(10):
                for _ in range(RPC_CALLS_BEFORE_RECONNECT):
                    await client.rpc.call(COMMANDS_EXCHANGE, 'wa.rpc.on_whatsapp', b'{}')
            # The channel restores queues in declaration order, so once this later
            # queue's consumer is back, every queue the channel tracks was redeclared.
            restored = asyncio.Event()
            await client.messages.consume('restore_probe', _record([], restored))
            before = _queues(container)

            container.exec(['rabbitmqctl', 'close_all_connections', 'reconnect test'])
            async with await aio_pika.connect(_url(container)) as connection:
                channel = await connection.channel()
                await channel.default_exchange.publish(
                    aio_pika.Message(b'probe'), routing_key='restore_probe'
                )
            async with asyncio.timeout(60):
                await restored.wait()
            after = _queues(container)
            await client.close()
            await responder.close()

        assert after == before


class TestRpcCutShort:
    @pytest.mark.anyio
    async def test_a_call_cancelled_before_it_listens_leaves_no_queue(
        self, rabbitmq_url, rabbitmq_container, mocker
    ):
        mocker.patch.object(BrokerRpc, 'UNUSED_QUEUE_MILLISECONDS', 500)

        declared = asyncio.Event()

        async def never_answers(*_args, **_kwargs):
            declared.set()
            await asyncio.Event().wait()

        client = RabbitBroker()
        await client.connect(rabbitmq_url)
        before = _queues(rabbitmq_container)
        mocker.patch.object(RobustQueue, 'consume', never_answers)

        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.5):
                await client.rpc.call(COMMANDS_EXCHANGE, 'wa.rpc.on_whatsapp', b'{}')

        assert declared.is_set()
        async with asyncio.timeout(10):
            while await asyncio.to_thread(_queues, rabbitmq_container) != before:
                pass
        await client.close()


class TestRpcWithAWedgedBroker:
    CALLER_DEADLINE_SECONDS = 0.1
    GUARD_SECONDS = 10

    @pytest.mark.anyio
    async def test_rpc_call_raises_the_callers_timeout_when_the_cleanup_hangs(
        self, rabbitmq_url, mocker
    ):
        reached = asyncio.Event()
        released = asyncio.Event()

        async def wedged_cancel(*_args, **_kwargs):
            # Like aiormq's Channel.rpc, which catches the cancel and then blocks on a
            # full write queue: a deadline that only cancels this never gets it back.
            reached.set()
            while not released.is_set():
                with contextlib.suppress(asyncio.CancelledError):
                    await released.wait()

        mocker.patch.object(RobustQueue, 'cancel', wedged_cancel)
        mocker.patch.object(BrokerRpc, 'CLEANUP_SECONDS', self.CALLER_DEADLINE_SECONDS)
        client = RabbitBroker(
            BrokerTopology(queues={'wedged_rpc': {}}, bindings=(), dead_letter_routes={})
        )
        await client.connect(rabbitmq_url)

        call = asyncio.create_task(self._call_with_deadline(client))
        done, _ = await asyncio.wait({call}, timeout=self.GUARD_SECONDS)
        released.set()
        (outcome,) = await asyncio.gather(call, return_exceptions=True)
        await client.close()

        assert reached.is_set()
        assert call in done
        assert isinstance(outcome, TimeoutError)

    async def _call_with_deadline(self, client: RabbitBroker) -> bytes:
        async with asyncio.timeout(self.CALLER_DEADLINE_SECONDS):
            return await client.rpc.call(DEFAULT_EXCHANGE, 'wedged_rpc', b'{}')


async def respond(url: str, queue: str, handler) -> aio_pika.abc.AbstractRobustConnection:
    """Stands in for the gateway, which answers the calls."""
    connection = await aio_pika.connect_robust(url)
    channel = await connection.channel()
    declared = await channel.declare_queue(queue, durable=True)

    async def on_request(message: aio_pika.abc.AbstractIncomingMessage) -> None:
        async with message.process():
            answer = await handler(message.body)
            reply = aio_pika.Message(answer, correlation_id=message.correlation_id)
            await channel.default_exchange.publish(reply, routing_key=message.reply_to)

    await declared.consume(on_request)
    return connection


async def _echo(body: bytes) -> bytes:
    return body


def _queues(container: RabbitMqContainer) -> set[str]:
    command = ['rabbitmqctl', 'list_queues', '--quiet', '--no-table-headers', 'name']
    return set(container.exec(command).output.decode().split())


class TestRetryQueue:
    @pytest.mark.anyio
    async def test_message_dead_letters_back_to_the_target_after_ttl(self, rabbitmq_url):
        received = asyncio.Event()
        captured: list[bytes] = []

        retry = {
            'x-message-ttl': 300,
            'x-dead-letter-exchange': '',
            'x-dead-letter-routing-key': 'retry_target',
        }
        broker = RabbitBroker(
            BrokerTopology(queues={'retry_target.retry': retry}, bindings=(), dead_letter_routes={})
        )
        await broker.connect(rabbitmq_url)
        await broker.messages.consume('retry_target', _record(captured, received))

        await broker.messages.publish(DEFAULT_EXCHANGE, 'retry_target.retry', b'delayed')

        async with asyncio.timeout(10):
            await received.wait()
        await broker.close()

        assert captured == [b'delayed']


def _record(captured: list[bytes], event: asyncio.Event):
    async def handler(delivery: Delivery) -> None:
        captured.append(delivery.body)
        event.set()

    return handler


class TestDeliveryLimit:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('route', 'queue', 'dead_letter_queue'),
        [
            ((COMMANDS_EXCHANGE, WHATSAPP_COMMAND_KEY), COMMANDS_QUEUE, DEAD_LETTER_QUEUE),
            ((DEFAULT_EXCHANGE, COMMANDS_QUEUE), COMMANDS_QUEUE, DEAD_LETTER_QUEUE),
            (
                (DEFAULT_EXCHANGE, EXCLUSIVE_COMMANDS_QUEUE),
                EXCLUSIVE_COMMANDS_QUEUE,
                DEAD_LETTER_QUEUE,
            ),
            (
                (DEFAULT_EXCHANGE, REPLIES_QUORUM_QUEUE),
                REPLIES_QUORUM_QUEUE,
                REPLIES_DEAD_LETTER_QUEUE,
            ),
            (
                (EVENTS_EXCHANGE, WHATSAPP_REPLY_KEY),
                REPLIES_QUORUM_QUEUE,
                REPLIES_DEAD_LETTER_QUEUE,
            ),
        ],
    )
    async def test_a_message_past_the_delivery_limit_goes_to_its_dlq(
        self, rabbitmq_url, route, queue, dead_letter_queue
    ):
        dead = asyncio.Event()
        dead_letters: list[bytes] = []
        broker = RabbitBroker()
        await broker.connect(rabbitmq_url)
        await broker.messages.consume(dead_letter_queue, _record(dead_letters, dead))

        async with await aio_pika.connect(rabbitmq_url) as connection:
            channel = await connection.channel()
            poisoned = await channel.get_queue(queue)
            await poisoned.consume(_crash_before_the_ack)
            await broker.messages.publish(*route, b'poison')

            async with asyncio.timeout(10):
                await dead.wait()
        await broker.close()

        assert dead_letters == [b'poison']

    @pytest.mark.anyio
    async def test_a_command_redelivered_up_to_the_limit_stays_queued(self, rabbitmq_url):
        limit = COMMANDS_QUEUE_ARGUMENTS['x-delivery-limit']
        broker = RabbitBroker()
        await broker.connect(rabbitmq_url)
        delivered = asyncio.Event()
        deliveries: list[bytes] = []

        async def crash_until_the_last_delivery(message: aio_pika.abc.AbstractIncomingMessage):
            deliveries.append(message.body)
            if len(deliveries) <= limit:
                await message.nack(requeue=True)
                return
            await message.ack()
            delivered.set()

        async with await aio_pika.connect(rabbitmq_url) as connection:
            channel = await connection.channel()
            commands = await channel.get_queue(COMMANDS_QUEUE)
            await commands.consume(crash_until_the_last_delivery)
            await channel.default_exchange.publish(
                aio_pika.Message(b'flaky'), routing_key=COMMANDS_QUEUE
            )

            async with asyncio.timeout(10):
                await delivered.wait()
        await broker.close()

        assert deliveries == [b'flaky'] * (limit + 1)


# Seconds each ladder step holds a rejected command in these tests, instead of 5 s, 30 s, 2 m.
STEP_SECONDS = (0.2, 0.4, 0.6)
MS_PER_SECOND = 1000


@pytest.fixture(scope='module')
def ladder_rabbitmq_url():
    with RabbitMqContainer('rabbitmq:3.13') as container:
        yield _url(container)


class _FailingHandler:
    """Fails its first `failures` runs through the RetryRouter, recording each attempt."""

    def __init__(self, broker: RabbitBroker, failures: int) -> None:
        self._failures = failures
        self._retries = RetryRouter(broker.messages, DEAD_LETTER_QUEUE)
        self.attempts: list[int] = []
        self.times: list[float] = []
        self.ran_twice = asyncio.Event()

    async def __call__(self, delivery: Delivery) -> None:
        envelope = json.loads(delivery.body)
        attempt = envelope.get('attempt', 1)
        self.attempts.append(attempt)
        self.times.append(time.monotonic())
        if len(self.attempts) == len(('first', 'second')):
            self.ran_twice.set()
        if len(self.attempts) <= self._failures:
            await self._retries.route(envelope, ExternalServiceError('down'), attempt)

    def waits(self) -> list[float]:
        return [later - earlier for earlier, later in itertools.pairwise(self.times)]


class TestRetryLadder:
    @pytest.fixture
    async def broker(self, ladder_rabbitmq_url):
        broker = RabbitBroker(short_ladder(*(int(s * MS_PER_SECOND) for s in STEP_SECONDS)))
        await broker.connect(ladder_rabbitmq_url)
        yield broker
        await broker.close()

    @pytest.mark.anyio
    @pytest.mark.parametrize(('exchange', 'routing_key'), COMMAND_ROUTES)
    async def test_a_failed_command_waits_its_step_then_comes_back(
        self, broker, exchange, routing_key
    ):
        handler = _FailingHandler(broker, failures=1)
        await broker.messages.consume(COMMANDS_QUEUE, handler)

        await broker.messages.publish(exchange, routing_key, json.dumps({'id': 'flaky'}).encode())
        async with asyncio.timeout(10):
            await handler.ran_twice.wait()

        assert handler.attempts[:2] == [1, 2]
        assert handler.waits()[0] >= STEP_SECONDS[0]

    @pytest.mark.anyio
    @pytest.mark.parametrize(('exchange', 'routing_key'), COMMAND_ROUTES)
    async def test_each_failure_waits_longer_until_the_dlq(self, broker, exchange, routing_key):
        dead = asyncio.Event()
        dead_letters: list[bytes] = []
        await broker.messages.consume(DEAD_LETTER_QUEUE, _record(dead_letters, dead))
        handler = _FailingHandler(broker, failures=RetryRouter.MAX_ATTEMPTS)
        await broker.messages.consume(COMMANDS_QUEUE, handler)

        await broker.messages.publish(exchange, routing_key, json.dumps({'id': 'down'}).encode())
        async with asyncio.timeout(10):
            await dead.wait()

        assert handler.attempts == [1, 2, RetryRouter.MAX_ATTEMPTS]
        waits = zip(handler.waits(), STEP_SECONDS, strict=False)
        assert all(wait >= step for wait, step in waits)
        assert [json.loads(body)['id'] for body in dead_letters] == ['down']

    @pytest.mark.anyio
    async def test_a_rejected_exclusive_command_comes_back_to_the_commands_queue(
        self, broker, ladder_rabbitmq_url
    ):
        returned = asyncio.Event()
        captured: list[bytes] = []
        await broker.messages.consume(COMMANDS_QUEUE, _record(captured, returned))

        async with await aio_pika.connect(ladder_rabbitmq_url) as connection:
            channel = await connection.channel()
            exclusive = await channel.get_queue(EXCLUSIVE_COMMANDS_QUEUE)
            await exclusive.consume(_reject)
            await broker.messages.publish(DEFAULT_EXCHANGE, EXCLUSIVE_COMMANDS_QUEUE, b'dl')

            async with asyncio.timeout(10):
                await returned.wait()

        assert captured == [b'dl']


async def _reject(message: aio_pika.abc.AbstractIncomingMessage) -> None:
    # What aio_pika does when the consume callback raises.
    await message.reject(requeue=False)


async def _crash_before_the_ack(message: aio_pika.abc.AbstractIncomingMessage) -> None:
    # A core that dies before its ack hands the command back the same way.
    await message.nack(requeue=True)


class TestConcurrency:
    @pytest.mark.anyio
    async def test_a_slow_message_does_not_block_the_next(self, rabbitmq_url):
        release = asyncio.Event()
        fast_done = asyncio.Event()

        async def handler(delivery: Delivery) -> None:
            if delivery.body == b'slow':
                await release.wait()
                return
            fast_done.set()

        broker = RabbitBroker()
        await broker.connect(rabbitmq_url)
        await broker.messages.consume('concurrency_q', handler)
        await broker.messages.publish(DEFAULT_EXCHANGE, 'concurrency_q', b'slow')
        await broker.messages.publish(DEFAULT_EXCHANGE, 'concurrency_q', b'fast')

        async with asyncio.timeout(10):
            await fast_done.wait()
        release.set()
        await broker.close()

        assert fast_done.is_set()

    @pytest.mark.anyio
    async def test_a_queue_of_one_runs_its_messages_one_at_a_time(self, rabbitmq_url):
        release = asyncio.Event()
        started: list[bytes] = []
        first_started = asyncio.Event()
        second_started = asyncio.Event()
        other_done = asyncio.Event()

        async def lane(delivery: Delivery) -> None:
            started.append(delivery.body)
            (second_started if len(started) > 1 else first_started).set()
            await release.wait()

        async def other(_: Delivery) -> None:
            other_done.set()

        broker = RabbitBroker()
        await broker.connect(rabbitmq_url)
        await broker.messages.consume('lane_q', lane, prefetch=1)
        await broker.messages.consume('beside_lane_q', other)
        await broker.messages.publish(DEFAULT_EXCHANGE, 'lane_q', b'first')
        await broker.messages.publish(DEFAULT_EXCHANGE, 'lane_q', b'second')
        await broker.messages.publish(DEFAULT_EXCHANGE, 'beside_lane_q', b'other')

        async with asyncio.timeout(10):
            await first_started.wait()
            await other_done.wait()
        held = list(started)
        release.set()
        async with asyncio.timeout(10):
            await second_started.wait()
        await broker.close()

        assert (held, started) == ([b'first'], [b'first', b'second'])


class TestGracefulDrain:
    @pytest.mark.anyio
    async def test_close_waits_for_the_in_flight_message(self, rabbitmq_url):
        started = asyncio.Event()
        release = asyncio.Event()
        finished: list[bytes] = []

        async def slow_handler(delivery: Delivery) -> None:
            started.set()
            await release.wait()
            finished.append(delivery.body)

        broker = RabbitBroker()
        await broker.connect(rabbitmq_url)
        await broker.messages.consume('drain_q', slow_handler)
        await broker.messages.publish(DEFAULT_EXCHANGE, 'drain_q', b'work')

        async with asyncio.timeout(10):
            await started.wait()

        close_task = asyncio.create_task(broker.close())
        release.set()
        async with asyncio.timeout(10):
            await close_task

        assert finished == [b'work']


class TestDrainWithBrokerGone:
    @pytest.mark.anyio
    async def test_close_completes_when_the_broker_shut_down_underneath(self):
        async def handler(_: Delivery) -> None:
            return None

        with RabbitMqContainer('rabbitmq:3.13') as container:
            broker = RabbitBroker()
            await broker.connect(_url(container))
            await broker.messages.consume('drain_gone_q', handler)
            container.exec(['rabbitmqctl', 'stop_app'])

            async with asyncio.timeout(30):
                await broker.close()


class TestConnectFailure:
    @pytest.mark.anyio
    async def test_raises_broker_connection_error_when_unreachable(self):
        broker = RabbitBroker()

        with pytest.raises(BrokerConnectionError):
            await broker.connect('amqp://guest:guest@127.0.0.1:1/')

    @pytest.mark.anyio
    async def test_consuming_before_connecting_raises(self):
        broker = RabbitBroker()

        with pytest.raises(RuntimeError, match='connect'):
            await broker.messages.consume('never_connected_q', _echo_delivery)


async def _echo_delivery(_: Delivery) -> None:
    return None
