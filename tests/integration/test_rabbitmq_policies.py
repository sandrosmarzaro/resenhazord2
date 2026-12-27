import json
from pathlib import Path

import aio_pika
import pytest
from testcontainers.rabbitmq import RabbitMqContainer

from bot.data.platform.broker_topology import (
    COMMANDS_QUEUE,
    COMMANDS_QUEUE_ARGUMENTS,
    EXCLUSIVE_COMMANDS_QUEUE,
    REPLIES_DEAD_LETTER_QUEUE,
)

POLICIES_SCRIPT = Path(__file__).parents[2] / 'observability' / 'rabbitmq' / 'policies.sh'
COMMANDS_MAX_LENGTH = 100
WEEK_MS = 7 * 24 * 60 * 60 * 1000
RETIRED_POLICY = 'replies-dead-letter'
# A rabbitmqctl that fails list_policies and runs everything else.
SHIM_DIR = '/tmp/failing-list-policies'
FAILING_LIST_POLICIES = (
    'case "$*" in *list_policies*) exit 1;; esac\nexec /opt/rabbitmq/sbin/rabbitmqctl "$@"'
)


@pytest.fixture(scope='module')
def container():
    with RabbitMqContainer('rabbitmq:3.13') as container:
        # The edge deploy pipes this same script into its broker container.
        result = container.exec(['sh', '-c', POLICIES_SCRIPT.read_text()])
        assert result.exit_code == 0, result.output.decode()
        yield container


@pytest.fixture
async def channel(container):
    params = container.get_connection_params()
    url = f'amqp://{container.username}:{container.password}@{params.host}:{params.port}/'
    async with await aio_pika.connect(url) as connection:
        yield await connection.channel()


class TestCommandsQueue:
    @pytest.mark.anyio
    @pytest.mark.parametrize('name', [COMMANDS_QUEUE, EXCLUSIVE_COMMANDS_QUEUE])
    async def test_a_full_queue_drops_the_oldest_command(self, channel, name):
        queue = await channel.declare_queue(
            name, durable=True, arguments=dict(COMMANDS_QUEUE_ARGUMENTS)
        )
        for number in range(COMMANDS_MAX_LENGTH + 1):
            message = aio_pika.Message(str(number).encode())
            await channel.default_exchange.publish(message, routing_key=queue.name)

        oldest = await queue.get(no_ack=True)

        assert oldest.body == b'1'


class TestDeadLetterQueue:
    def test_dead_letters_keep_a_week_at_most(self, container):
        command = ['rabbitmqctl', '-q', 'list_policies', '--formatter', 'json']

        policies = json.loads(container.exec(command).output)

        retention = next(policy for policy in policies if policy['name'] == 'dlq-retention')
        assert json.loads(retention['definition'])['message-ttl'] == WEEK_MS

    @pytest.mark.anyio
    async def test_bounds_the_replies_dlq_too(self, container, channel):
        await channel.declare_queue(REPLIES_DEAD_LETTER_QUEUE, durable=True)
        command = ['rabbitmqctl', '-q', 'list_queues', 'name', 'policy', '--formatter', 'json']

        queues = json.loads(container.exec(command).output)

        policy = next(queue['policy'] for queue in queues if queue['name'] == 'replies.dlq')
        assert policy == 'dlq-retention'


class TestRepliesQueue:
    def test_clears_the_dead_letter_policy_of_the_classic_replies_queue(self, container):
        definition = '{"dead-letter-exchange":""}'
        container.exec(['rabbitmqctl', '-q', 'set_policy', RETIRED_POLICY, '^replies$', definition])

        result = container.exec(['sh', '-c', POLICIES_SCRIPT.read_text()])

        assert (result.exit_code, RETIRED_POLICY in _policy_names(container)) == (0, False)

    def test_fails_when_it_cannot_list_the_policies(self, container):
        install = (
            'mkdir -p "$1" && printf "%s\\n" "$2" > "$1/rabbitmqctl" && chmod +x "$1/rabbitmqctl"'
        )
        container.exec(['sh', '-c', install, 'sh', SHIM_DIR, FAILING_LIST_POLICIES])
        script = f'PATH={SHIM_DIR}:$PATH\n{POLICIES_SCRIPT.read_text()}'

        result = container.exec(['sh', '-c', script])

        assert result.exit_code != 0


def _policy_names(container) -> set[str]:
    command = ['rabbitmqctl', '-q', 'list_policies', '--formatter', 'json']
    return {policy['name'] for policy in json.loads(container.exec(command).output)}
