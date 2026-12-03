import asyncio
import contextlib
import hashlib
import hmac
import os
import re
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import ClassVar
from urllib.parse import urlencode


class MediaLinkError(Exception):
    """Raised for a media link that is forged, expired or points at nothing."""


@dataclass(frozen=True)
class MediaLinks:
    """Spools reply media on the core's disk and signs short-lived links to it (#437).

    The gateway fetches the file instead of getting its bytes inside the reply JSON, so
    its memory stays flat whatever the size."""

    # Long enough for a reply that waits out a WhatsApp reconnect in the queue; a later
    # redelivery finds the link expired and the gateway answers with a text.
    TTL_SECONDS: ClassVar[int] = 600
    SWEEP_SECONDS: ClassVar[int] = 60
    ID_PATTERN: ClassVar[re.Pattern[str]] = re.compile(r'[0-9a-f]{32}')

    base_url: str
    secret: bytes
    spool: Path
    clock: Callable[[], float] = field(default=time.time)

    async def publish(self, media: bytes | Path) -> str:
        media_id = uuid.uuid4().hex
        published = self.clock()
        self.spool.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(self._store, media, self.spool / media_id, published)
        expires = int(published) + self.TTL_SECONDS
        query = urlencode({'exp': expires, 'sig': self._sign(media_id, expires)})
        return f'{self.base_url}/media/{media_id}?{query}'

    def open(self, media_id: str, expires: int, signature: str) -> Path:
        path = self.spool / media_id
        refusal = self._refusal(media_id, expires, signature) or (
            None if path.is_file() else 'gone'
        )
        if refusal:
            raise MediaLinkError(refusal)
        return path

    def sweep(self) -> None:
        # By age, not on download: a reply deferred by a reconnect fetches its media again.
        oldest = self.clock() - self.TTL_SECONDS
        for path in self.spool.glob('*'):
            # yt-dlp renames and removes its own files here while it downloads.
            with contextlib.suppress(FileNotFoundError):
                if path.stat().st_mtime < oldest:
                    path.unlink(missing_ok=True)

    @staticmethod
    def _store(media: bytes | Path, path: Path, published: float) -> None:
        if isinstance(media, Path):
            # A download yt-dlp left in the spool is renamed, never read (#437).
            media.rename(path)
        else:
            path.write_bytes(media)
        # The sweep ages it from its link, not from when yt-dlp last wrote it.
        os.utime(path, (published, published))

    def _refusal(self, media_id: str, expires: int, signature: str) -> str | None:
        # The id is checked first: it becomes a path under the spool.
        if not self.ID_PATTERN.fullmatch(media_id):
            return 'unknown id'
        if not hmac.compare_digest(signature.encode(), self._sign(media_id, expires).encode()):
            return 'bad signature'
        if expires < self.clock():
            return 'expired'
        return None

    def _sign(self, media_id: str, expires: int) -> str:
        message = f'{media_id}.{expires}'.encode()
        return hmac.new(self.secret, message, hashlib.sha256).hexdigest()
