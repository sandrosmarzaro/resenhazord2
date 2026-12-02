from dataclasses import dataclass


@dataclass(frozen=True)
class DownloadedMedia:
    """A link's video, or its photos when the post has none."""

    title: str
    video: bytes | None = None
    photos: tuple[bytes, ...] = ()
