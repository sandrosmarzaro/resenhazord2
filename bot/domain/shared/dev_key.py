from typing import ClassVar

from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import Platform


class DevKey:
    _NAMESPACED_PLATFORMS: ClassVar[frozenset[Platform]] = frozenset(
        {Platform.DISCORD, Platform.TELEGRAM}
    )

    @classmethod
    def of(cls, data: CommandData) -> str:
        # A bare Discord or Telegram id could be read as a WhatsApp number.
        if data.platform in cls._NAMESPACED_PLATFORMS:
            return f'{data.platform}:{data.sender_jid}'
        return data.sender_jid
