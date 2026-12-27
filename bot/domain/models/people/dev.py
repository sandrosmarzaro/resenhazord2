from dataclasses import dataclass
from typing import Self

from bot.domain.models.command.config import Platform


@dataclass(frozen=True)
class Dev:
    id: str
    platform: Platform

    @classmethod
    def of(cls, key: str) -> Self:
        # Only Discord and Telegram ids carry their platform (DevKey).
        platform, separator, _ = key.partition(':')
        return cls(key, Platform(platform) if separator else Platform.WHATSAPP)
