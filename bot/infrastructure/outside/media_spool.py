import contextlib
import os
import re
import stat
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import ClassVar, Self

import structlog

from bot.infrastructure.outside.media_links import MediaLinks

logger = structlog.get_logger()


@dataclass(frozen=True)
class MediaSpool:
    """The core's disk for reply media (#437, #462).

    Downloads land here, and a reply links to them (WhatsApp) or uploads them (Discord,
    Telegram) from here. The sweep clears what no reply took: a failed download's part
    files, and a file whose reply never went out."""

    SWEEP_SECONDS: ClassVar[int] = 60
    DEFAULT_DIRECTORY: ClassVar[str] = 'resenhazord-media'
    PRIVATE_MODE: ClassVar[int] = 0o700
    # A media id, as a download or a link names it, then the extensions yt-dlp, ffmpeg
    # and the RedGifs download add: .mp4, .f137.mp4.part, .mp4.part-Frag3, .download.
    OWN_NAME: ClassVar[re.Pattern[str]] = re.compile(r'[0-9a-f]{32}(\.[A-Za-z0-9-]+)*')

    path: Path
    clock: Callable[[], float] = field(default=time.time)

    @classmethod
    def private_default(cls) -> Self:
        # The same directory on every start, so the sweep reclaims what a crash left.
        path = Path(tempfile.gettempdir()) / cls.DEFAULT_DIRECTORY
        with contextlib.suppress(FileExistsError):
            path.mkdir(mode=cls.PRIVATE_MODE)
        if cls._is_own_private_directory(path):
            return cls(path)
        # The temp directory is shared, and the sweep must never follow someone else's
        # entry, so a name taken there gets a fresh directory for this run instead.
        logger.warning('media_spool_default_untrusted', path=str(path))
        return cls(Path(tempfile.mkdtemp(prefix=f'{cls.DEFAULT_DIRECTORY}-')))

    def sweep(self) -> None:
        # By age, not on download: a reply deferred by a reconnect fetches its media again.
        oldest = self.clock() - MediaLinks.TTL_SECONDS
        for path in self.path.glob('*'):
            # MEDIA_SPOOL_DIR may hold others' files, so only the spool's own names go.
            if not self.OWN_NAME.fullmatch(path.name):
                continue
            # yt-dlp renames and removes its own files here while it downloads.
            with contextlib.suppress(FileNotFoundError):
                status = path.lstat()
                if stat.S_ISREG(status.st_mode) and status.st_mtime < oldest:
                    path.unlink(missing_ok=True)

    @classmethod
    def _is_own_private_directory(cls, path: Path) -> bool:
        # lstat, so a symlink is never taken for the directory it points to.
        status = path.lstat()
        return (
            stat.S_ISDIR(status.st_mode)
            and status.st_uid == os.getuid()
            and stat.S_IMODE(status.st_mode) == cls.PRIVATE_MODE
        )
