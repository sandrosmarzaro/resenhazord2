import json
from typing import ClassVar

import structlog

from bot.data.platform.broker_topology import WHATSAPP_SESSION_QUEUE
from bot.domain.models.chats.link_state import LinkState, LinkStatus
from bot.infrastructure.platform.whatsapp_link import WhatsAppLink
from bot.ports.platform.broker_port import BrokerPort, Delivery

logger = structlog.get_logger()


class SessionEventConsumer:
    """Keeps what the gateway tells about its WhatsApp session, for the owner's screen."""

    # In order: a late loss must not cover the pairing that followed it.
    PREFETCH: ClassVar[int] = 1
    _STATUSES: ClassVar[frozendict[str, LinkStatus]] = frozendict(
        {
            'session_open': LinkStatus.OPEN,
            'session_lost': LinkStatus.LOST,
            'pairing_code': LinkStatus.PAIRING,
        }
    )

    def __init__(self, broker: BrokerPort, link: WhatsAppLink) -> None:
        self._broker = broker
        self._link = link

    async def start(self) -> None:
        await self._broker.consume(WHATSAPP_SESSION_QUEUE, self._handle, prefetch=self.PREFETCH)

    async def _handle(self, delivery: Delivery) -> None:
        try:
            event = json.loads(delivery.body)
            status = self._STATUSES.get(event['event'])
            # An event from a newer gateway.
            if status is None:
                return
            if status is LinkStatus.LOST:
                # The Grafana alert looks for it, since the gateway's own logs don't reach Loki.
                logger.warning('whatsapp_session_lost')
            state = LinkState(status=status, since=event['at'], pairing_code=event.get('code'))
            await self._link.record(state)
        except Exception:
            logger.exception('session_event_error')
