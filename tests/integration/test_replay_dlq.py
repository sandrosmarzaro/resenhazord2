import asyncio
import json
from datetime import UTC, datetime

import aio_pika
import pytest

from bot.adapters.broker.command_consumer import CommandConsumer
from bot.infrastructure.broker.broker import RabbitBroker
from bot.infrastructure.broker.broker_topology import BrokerTopology
from bot.infrastructure.broker.dead_letters import DeadLetters, LetterAction
from bot.ports.platform.broker_port import Delivery

REPLAY, DELETE = LetterAction
DIED_AT = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)


def _dead_letter(text: str) -> aio_pika.Message:
    envelope = {
        'id': f'corr-{text}',
        'data': {'text': text, 'jid': 'g@g.us', 'sender_jid': 'u@s.whatsapp.net'},
    }
    return aio_pika.Message(json.dumps(envelope).encode(), timestamp=DIED_AT)


@pytest.fixture
async def connection(rabbitmq_url):
    async with await aio_pika.connect(rabbitmq_url) as connection:
        channel = await connection.channel()
        await BrokerTopology().declare(channel)
        for name in (CommandConsumer.DLQ_QUEUE, CommandConsumer.COMMANDS_QUEUE):
            queue = await channel.get_queue(name)
            await queue.purge()
        for text in ('ping', 'pong'):
            await channel.default_exchange.publish(
                _dead_letter(text), routing_key=CommandConsumer.DLQ_QUEUE
            )
        yield connection


async def _drain(connection, name: str) -> list[dict]:
    channel = await connection.channel()
    queue = await channel.get_queue(name)
    envelopes = []
    while message := await queue.get(no_ack=True, fail=False):
        envelopes.append(json.loads(message.body))
    return envelopes


class TestPreview:
    @pytest.mark.anyio
    async def test_lists_the_dead_letters(self, connection, rabbitmq_url):
        dead_letters = await DeadLetters(rabbitmq_url).preview()

        assert [(letter.id, letter.chat, letter.text) for letter in dead_letters] == [
            ('corr-ping', 'g@g.us', 'ping'),
            ('corr-pong', 'g@g.us', 'pong'),
        ]
        assert {letter.failed_at for letter in dead_letters} == {DIED_AT}

    @pytest.mark.anyio
    async def test_keeps_the_dead_letters_queued(self, connection, rabbitmq_url):
        await DeadLetters(rabbitmq_url).preview()

        assert len(await _drain(connection, CommandConsumer.DLQ_QUEUE)) == 2

    @pytest.mark.anyio
    async def test_dates_a_command_the_broker_gave_up_on(self, connection, rabbitmq_url):
        channel = await connection.channel()
        dead_letters = await channel.get_queue(CommandConsumer.DLQ_QUEUE)
        await dead_letters.purge()
        source = await channel.declare_queue(
            exclusive=True,
            arguments={
                'x-dead-letter-exchange': '',
                'x-dead-letter-routing-key': CommandConsumer.DLQ_QUEUE,
            },
        )
        envelope = {'id': 'poison', 'data': {'text': None, 'jid': 'g@g.us'}}
        before = datetime.now(UTC).replace(microsecond=0)
        await channel.default_exchange.publish(
            aio_pika.Message(json.dumps(envelope).encode()), routing_key=source.name
        )
        await (await source.get()).reject()

        async with asyncio.timeout(10):
            while not (letters := await DeadLetters(rabbitmq_url).preview()):
                pass
        [letter] = letters

        assert letter.text == ''
        assert letter.failed_at is not None
        assert letter.failed_at >= before

    @pytest.mark.anyio
    async def test_two_listings_at_once_see_the_same(self, connection, rabbitmq_url):
        dead_letters = DeadLetters(rabbitmq_url)

        one, other = await asyncio.gather(dead_letters.preview(), dead_letters.preview())

        assert one == other
        assert len(one) == 2

    @pytest.mark.anyio
    async def test_says_who_sent_it(self, connection, rabbitmq_url):
        channel = await connection.channel()
        await (await channel.get_queue(CommandConsumer.DLQ_QUEUE)).purge()
        envelope = {'id': 'one', 'data': {'text': 'ping', 'jid': '1@lid', 'push_name': 'Ana'}}
        await channel.default_exchange.publish(
            aio_pika.Message(json.dumps(envelope).encode()), routing_key=CommandConsumer.DLQ_QUEUE
        )

        [letter] = await DeadLetters(rabbitmq_url).preview()

        assert (letter.sender, letter.failed_at) == ('Ana', None)

    @pytest.mark.anyio
    async def test_dates_an_undated_one_by_its_hand_off(self, connection, rabbitmq_url):
        channel = await connection.channel()
        await (await channel.get_queue(CommandConsumer.DLQ_QUEUE)).purge()
        envelope = {
            'id': 'one',
            'handed_off_at': DIED_AT.timestamp(),
            'data': {'text': 'ping', 'jid': 'g@g.us'},
        }
        await channel.default_exchange.publish(
            aio_pika.Message(json.dumps(envelope).encode()), routing_key=CommandConsumer.DLQ_QUEUE
        )

        [letter] = await DeadLetters(rabbitmq_url).preview()

        assert letter.failed_at == DIED_AT


class TestSettle:
    @pytest.mark.anyio
    async def test_replays_one_and_deletes_the_other(self, connection, rabbitmq_url):
        settled = await DeadLetters(rabbitmq_url).settle({'corr-ping': DELETE, 'corr-pong': REPLAY})

        [command] = await _drain(connection, CommandConsumer.COMMANDS_QUEUE)
        assert settled == 2
        assert command['id'] == 'corr-pong'
        assert await _drain(connection, CommandConsumer.DLQ_QUEUE) == []

    @pytest.mark.anyio
    @pytest.mark.parametrize('action', LetterAction)
    async def test_leaves_what_nobody_chose(self, connection, rabbitmq_url, action):
        settled = await DeadLetters(rabbitmq_url).settle({'corr-pong': action, 'corr-gone': action})

        [left] = await _drain(connection, CommandConsumer.DLQ_QUEUE)
        assert settled == 1
        assert left['id'] == 'corr-ping'

    @pytest.mark.anyio
    async def test_replayed_commands_restart_the_retry_ladder(self, connection, rabbitmq_url):
        both = asyncio.Event()
        runs: list[tuple[int, bool]] = []

        async def record(delivery: Delivery) -> None:
            envelope = json.loads(delivery.body)
            runs.append((envelope['attempt'], envelope['replayed']))
            if len(runs) == len(('ping', 'pong')):
                both.set()

        broker = RabbitBroker()
        await broker.connect(rabbitmq_url)
        await DeadLetters(rabbitmq_url).settle({'corr-ping': REPLAY, 'corr-pong': REPLAY})

        await broker.messages.consume(CommandConsumer.COMMANDS_QUEUE, record)
        async with asyncio.timeout(10):
            await both.wait()
        await broker.close()

        assert runs == [(1, True), (1, True)]
