from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Self

from bot.domain.commands.base import Platform


@dataclass(frozen=True)
class DownloadTarget:
    """How large a yt-dlp download may be, and the spool of a reply that carries it by
    reference (#437)."""

    MIB: ClassVar[int] = 1024 * 1024
    # Under the 24 MiB reply ceiling once base64-encoded (ReplyCeiling), so yt-dlp
    # picks a format the gateway can take instead of one the core refuses to send.
    INLINE_MAX_BYTES: ClassVar[int] = 16 * MIB
    # WhatsApp's video limit, once reply media goes by reference and skips that ceiling.
    REFERENCE_MAX_BYTES: ClassVar[int] = 100 * MIB

    max_bytes: int
    spool: Path | None = None

    @classmethod
    def for_reply(cls, spool: Path | None = None, platform: str | None = None) -> Self:
        # Discord and Telegram send media inline, so they keep the inline cap.
        if spool is None or platform != Platform.WHATSAPP:
            return cls(cls.INLINE_MAX_BYTES)
        return cls(cls.REFERENCE_MAX_BYTES, spool)
