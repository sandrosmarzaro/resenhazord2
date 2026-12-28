import aio_pika

from bot.infrastructure.broker.broker_topology import BrokerTopology


class BrokerConnectionError(Exception):
    """Raised when the broker connection cannot be established."""


class BrokerLinks:
    """The connections to RabbitMQ: one publishes, the other consumes."""

    def __init__(self, topology: BrokerTopology) -> None:
        self.topology = topology
        self._publish_connection: aio_pika.abc.AbstractRobustConnection | None = None
        self._consume_connection: aio_pika.abc.AbstractRobustConnection | None = None
        self._publish_channel: aio_pika.abc.AbstractRobustChannel | None = None
        self._consume_channel: aio_pika.abc.AbstractRobustChannel | None = None

    @property
    def publishing(self) -> aio_pika.abc.AbstractRobustChannel:
        return _active(self._publish_channel)

    @property
    def consuming(self) -> aio_pika.abc.AbstractRobustChannel:
        return _active(self._consume_channel)

    async def open(self, url: str, prefetch: int) -> None:
        try:
            # On a shared connection, a publish made while consuming never gets its confirm.
            self._publish_connection = await aio_pika.connect_robust(url)
            self._consume_connection = await aio_pika.connect_robust(url)
            # initialize() and not an await, whose annotation drops the robust type.
            self._publish_channel = self._publish_connection.channel(publisher_confirms=True)
            await self._publish_channel.initialize()
            self._consume_channel = self._consume_connection.channel()
            await self._consume_channel.initialize()
            await self._consume_channel.set_qos(prefetch_count=prefetch)
            # Only here: a declare made while consuming wedges the next publish.
            await self.topology.declare(self._publish_channel)
        except (OSError, aio_pika.exceptions.AMQPError) as error:
            raise BrokerConnectionError(str(error)) from error

    async def new_channel(self, prefetch: int) -> aio_pika.abc.AbstractRobustChannel:
        # A channel per consumer, because the prefetch belongs to the channel (#595).
        channel = _active(self._consume_connection).channel()
        await channel.initialize()
        await channel.set_qos(prefetch_count=prefetch)
        return channel

    async def close(self) -> None:
        for connection in (self._publish_connection, self._consume_connection):
            if connection:
                await connection.close()
        self._publish_connection = None
        self._consume_connection = None
        self._publish_channel = None
        self._consume_channel = None


def _active[Link](link: Link | None) -> Link:
    if link is None:
        message = 'Broker channel not connected; call connect() first'
        raise RuntimeError(message)
    return link


async def publish_on(
    channel: aio_pika.abc.AbstractRobustChannel,
    exchange: str,
    routing_key: str,
    message: aio_pika.Message,
) -> None:
    # ensure=False: a declare made while consuming wedges the publish.
    target = await channel.get_exchange(exchange, ensure=False)
    await target.publish(message, routing_key=routing_key)
