import mmap
import re
from pathlib import Path
from typing import ClassVar


class Mp4:
    SIGNATURE: ClassVar[bytes] = b'ftyp'
    SIGNATURE_OFFSET: ClassVar[slice] = slice(4, 8)
    # Every track has a `hdlr` box; an audio track's handler type is `soun`.
    SOUND_HANDLER: ClassVar[re.Pattern[bytes]] = re.compile(rb'hdlr.{8}soun', re.DOTALL)

    @classmethod
    def is_silent(cls, video: bytes | Path) -> bool:
        if isinstance(video, bytes):
            return cls._is_silent(video)
        # Mapped, not read: the search pages the file in without copying it to the heap.
        with (
            video.open('rb') as file,
            mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapped,
        ):
            return cls._is_silent(mapped)

    @classmethod
    def _is_silent(cls, buffer: bytes | mmap.mmap) -> bool:
        is_mp4 = buffer[cls.SIGNATURE_OFFSET] == cls.SIGNATURE
        return is_mp4 and not cls.SOUND_HANDLER.search(buffer)
