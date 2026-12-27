import json
from typing import ClassVar

import structlog

from bot.application.chats.chat_directory import ChatDirectory
from bot.domain.models.command.config import Platform
from bot.domain.services.group.group_welcome import GroupWelcomeService
from bot.domain.services.group.steal_group import StealGroupService
from bot.ports.platform.broker_port import BrokerPort, Delivery

logger = structlog.get_logger()


class GroupEventConsumer:
    QUEUE = 'group_events'
    # The bot itself came in or out.
    _MEMBERSHIP: ClassVar[frozenset[str]] = frozenset({'joined', 'left'})

    def __init__(
        self,
        broker: BrokerPort,
        steal_group: StealGroupService,
        group_welcome: GroupWelcomeService,
        chats: ChatDirectory,
    ) -> None:
        self._broker = broker
        self._chats = chats
        self._handlers = {'promote': steal_group, 'joined': group_welcome}

    async def start(self) -> None:
        await self._broker.consume(self.QUEUE, self._handle)

    async def _handle(self, delivery: Delivery) -> None:
        try:
            data = json.loads(delivery.body)
            action = data.get('action')
            if handler := self._handlers.get(action):
                await handler.run(data)
            if action in self._MEMBERSHIP:
                await self._chats.refresh(Platform.WHATSAPP)
        except Exception:
            logger.exception('group_event_error')
