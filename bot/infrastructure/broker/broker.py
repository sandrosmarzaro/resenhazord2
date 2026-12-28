from bot.infrastructure.broker.broker_links import BrokerLinks
from bot.infrastructure.broker.broker_messages import BrokerMessages
from bot.infrastructure.broker.broker_topology import BrokerTopology
from bot.infrastructure.broker.rpc import BrokerRpc


class RabbitBroker:
    def __init__(self, topology: BrokerTopology = BrokerTopology()) -> None:
        self._links = BrokerLinks(topology)
        self.messages = BrokerMessages(self._links)
        self.rpc = BrokerRpc(self._links)

    async def connect(self, url: str) -> None:
        await self._links.open(url, BrokerMessages.PREFETCH_COUNT)

    async def close(self) -> None:
        await self.messages.stop_consuming()
        await self._links.close()
