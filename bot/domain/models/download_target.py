import tempfile
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Self

from bot.domain.commands.base import Platform


@dataclass(frozen=True)
class DownloadTarget:
    """Where a video download (yt-dlp, RedGifs) lands and how large it may be (#437).

    Inline, it lands in a temp directory and comes back as bytes. With a spool, the reply
    carries it by reference: it lands in the spool and comes back as its path, so the core
    never holds the video in memory."""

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

    @contextmanager
    def file(self) -> Iterator[Path]:
        # A fresh name for the download. Leftovers in the spool expire with its sweep.
        if self.spool is None:
            with tempfile.TemporaryDirectory() as directory:
                yield Path(directory) / 'video'
            return
        self.spool.mkdir(parents=True, exist_ok=True)
        yield self.spool / uuid.uuid4().hex

    def keep(self, file: Path) -> bytes | Path:
        return file if self.spool else file.read_bytes()
