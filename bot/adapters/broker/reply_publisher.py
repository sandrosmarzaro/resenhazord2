from typing import Any

from bot.adapters.broker.delivery_guard import DeliveryGuard
from bot.adapters.broker.reply_ceiling import ReplyCeiling
from bot.adapters.whatsapp.video_thumbnail import VideoThumbnail
from bot.data.platform.broker_topology import EVENTS_EXCHANGE, WHATSAPP_REPLY_KEY
from bot.domain.models.contents.message import BotMessage
from bot.infrastructure.bug_report.command_trail import CommandTrail
from bot.infrastructure.outside.media_links import MediaLinks
from bot.ports.platform.broker_port import BrokerPort


class ReplyPublisher:
    """Hands a command's final reply to the gateway."""

    def __init__(
        self, broker: BrokerPort, delivery: DeliveryGuard, media_links: MediaLinks | None
    ) -> None:
        self._broker = broker
        self._delivery = delivery
        self._media_links = media_links

    async def publish(self, envelope: dict[str, Any], messages: list[BotMessage]) -> None:
        # Only WhatsApp needs a thumbnail sent: Baileys can't draw one on the edge.
        for message in messages:
            await VideoThumbnail.attach(message)
        reply, body = await ReplyCeiling.encode(envelope['id'], messages, self._media_links)
        await self._broker.publish(
            EVENTS_EXCHANGE, WHATSAPP_REPLY_KEY, body, correlation_id=envelope['id']
        )
        for payload in reply['messages']:
            content = payload['content']
            summary = content.get('text') or content.get('caption') or content['type']
            CommandTrail.remember(payload.get('message_id'), summary)
        # Only now: a crash before this line lets the redelivery run again.
        await self._delivery.mark_answered(envelope)
