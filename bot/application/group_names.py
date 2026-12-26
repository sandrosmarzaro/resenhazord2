import asyncio
from collections.abc import Iterable
from typing import ClassVar

import structlog
from aio_pika.exceptions import AMQPError

from bot.adapters.whatsapp.port import WhatsAppPort

logger = structlog.get_logger()


class GroupNames:
    """The names WhatsApp groups have now, for the owner's screens."""

    # The page waits on it, and shows the id of a group nobody named.
    TIMEOUT_SECONDS: ClassVar[float] = 5.0
    _GROUP_SUFFIX: ClassVar[str] = '@g.us'

    def __init__(self) -> None:
        self._whatsapp: WhatsAppPort | None = None

    def connect(self, whatsapp: WhatsAppPort) -> None:
        self._whatsapp = whatsapp

    async def of(self, chats: Iterable[str]) -> dict[str, str]:
        if self._whatsapp is None:
            return {}
        groups = [chat for chat in chats if chat.endswith(self._GROUP_SUFFIX)]
        names = await asyncio.gather(*(self._name(self._whatsapp, group) for group in groups))
        return {group: name for group, name in zip(groups, names, strict=True) if name}

    async def _name(self, whatsapp: WhatsAppPort, group: str) -> str | None:
        try:
            async with asyncio.timeout(self.TIMEOUT_SECONDS):
                return (await whatsapp.group_metadata(group)).get('subject')
        except (OSError, RuntimeError, AMQPError) as error:
            # The bot may have left the group, or WhatsApp may be down.
            logger.warning('group_name_unavailable', error_type=type(error).__name__)
            return None
