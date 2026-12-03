from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DownloadedMedia:
    """A link's video, or its photos when the post has none."""

    title: str
    video: bytes | None = None
    photos: tuple[bytes, ...] = ()
    # The video when its reply goes by reference: the file yt-dlp left in the spool (#437).
    spooled: Path | None = None
