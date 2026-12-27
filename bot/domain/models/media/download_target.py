import tempfile
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Self

from bot.data.media.download_errors import FILE_TOO_LARGE_MESSAGE
from bot.domain.exceptions import DownloadError


@dataclass(frozen=True)
class DownloadTarget:
    """Where a video download (yt-dlp, RedGifs) lands and how large it may be (#437).

    Inline, it lands in a temp directory and comes back as bytes. With a spool, the reply
    takes it from disk (a WhatsApp link, a Discord or Telegram upload): it lands in the
    spool and comes back as its path, so the core never holds the video in memory."""

    MIB: ClassVar[int] = 1024 * 1024
    # Under the 24 MiB reply ceiling once it is in base64.
    INLINE_MAX_BYTES: ClassVar[int] = 16 * MIB

    max_bytes: int
    spool: Path | None = None

    @classmethod
    def for_reply(cls, spool: Path | None = None, max_bytes: int | None = None) -> Self:
        if spool is None or max_bytes is None:
            return cls(cls.INLINE_MAX_BYTES)
        return cls(max_bytes, spool)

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
        # A remux or a merge can come out over a cap that the download itself kept.
        size = file.stat().st_size
        if size > self.max_bytes:
            file.unlink()
            raise DownloadError(FILE_TOO_LARGE_MESSAGE, detail=f'{size} > {self.max_bytes} bytes')
        if self.spool is None:
            return file.read_bytes()
        # Aged from now, or the spool's sweep could take it before the reply sends it.
        file.touch()
        return file
