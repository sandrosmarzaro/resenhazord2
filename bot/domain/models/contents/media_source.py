from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar


@dataclass(frozen=True)
class MediaUrl:
    url: str
    TYPE_SUFFIX: ClassVar[str] = ''
    buffer: ClassVar[None] = None

    def to_dict(self) -> dict:
        return {'url': self.url}


@dataclass(frozen=True)
class Buffer:
    data: bytes
    TYPE_SUFFIX: ClassVar[str] = '_buffer'

    @property
    def buffer(self) -> bytes:
        return self.data

    def to_dict(self) -> dict:
        return {}


@dataclass(frozen=True)
class SpooledFile:
    """A download left in the reply spool, which the reply links to (#437)."""

    path: Path
    # The gateway sends it as the buffer it fetches from the link.
    TYPE_SUFFIX: ClassVar[str] = '_buffer'
    buffer: ClassVar[None] = None

    def to_dict(self) -> dict:
        return {}


def held(data: bytes | Path) -> Buffer | SpooledFile:
    # A download in the reply spool stays a file, never read into memory (#437).
    return SpooledFile(data) if isinstance(data, Path) else Buffer(data)
