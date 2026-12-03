import contextlib
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import ClassVar, Self

from bot.infrastructure.media_links import MediaLinks


@dataclass(frozen=True)
class MediaSpool:
    """The core's disk for reply media (#437, #462).

    Downloads land here, and a reply links to them (WhatsApp) or uploads them (Discord,
    Telegram) from here. The sweep clears what no reply took: a failed download's part
    files, and a file whose reply never went out."""

    SWEEP_SECONDS: ClassVar[int] = 60
    DEFAULT_DIRECTORY: ClassVar[str] = 'resenhazord-media'
    PRIVATE_MODE: ClassVar[int] = 0o700

    path: Path
    clock: Callable[[], float] = field(default=time.time)

    @classmethod
    def private_default(cls) -> Self:
        # The same directory on every start, so the sweep reclaims what a crash left.
        path = Path(tempfile.gettempdir()) / cls.DEFAULT_DIRECTORY
        path.mkdir(mode=cls.PRIVATE_MODE, exist_ok=True)
        # Raises on a directory another user made there first.
        path.chmod(cls.PRIVATE_MODE)
        return cls(path)

    def sweep(self) -> None:
        # By age, not on download: a reply deferred by a reconnect fetches its media again.
        oldest = self.clock() - MediaLinks.TTL_SECONDS
        for path in self.path.glob('*'):
            # Every file the spool makes starts with a media id, and MEDIA_SPOOL_DIR may
            # hold others.
            if not MediaLinks.ID_PATTERN.match(path.name):
                continue
            # yt-dlp renames and removes its own files here while it downloads.
            with contextlib.suppress(FileNotFoundError):
                if path.stat().st_mtime < oldest:
                    path.unlink(missing_ok=True)
