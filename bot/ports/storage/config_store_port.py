from typing import Protocol

from bot.domain.models.chats.chat_config import ChatConfig, ChatKey, ConfigChange
from bot.domain.models.chats.switches import Maintenance, Switches


class ConfigStorePort(Protocol):
    async def load(self, platform: str, native_id: str) -> ChatConfig: ...

    async def apply(self, key: ChatKey, change: ConfigChange) -> None: ...


class SwitchStorePort(Protocol):
    async def load(self) -> Switches: ...

    async def set_maintenance(self, actor: str, maintenance: Maintenance) -> None: ...
