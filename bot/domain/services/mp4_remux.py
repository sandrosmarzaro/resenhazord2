from pathlib import Path
from typing import ClassVar

from bot.domain.exceptions import VideoRemuxError
from bot.infrastructure.child_process import run_process


class Mp4Remux:
    # WhatsApp shows "something is wrong with the video file" for some valid mp4s
    # (RedGifs: M4V brand, no edit list on a B-frame track, edts after mdia). Copying
    # the streams into a fresh ffmpeg mp4 fixes it without re-encoding.
    _TIMEOUT_SECONDS: ClassVar[float] = 60
    _INPUT_ARGS: ClassVar[tuple[str, ...]] = (
        '-protocol_whitelist',
        'file',
        '-format_whitelist',
        'mov',
    )
    _REMUX_ARGS: ClassVar[tuple[str, ...]] = ('-c', 'copy', '-movflags', '+faststart')

    @classmethod
    async def remux(cls, source: Path, target: Path) -> None:
        # Files both ways, never bytes: faststart seeks back to move the index to the
        # front, and a 100 MiB video stays on disk (#437).
        await run_process(
            'ffmpeg',
            '-v',
            'error',
            *cls._INPUT_ARGS,
            '-i',
            str(source),
            *cls._REMUX_ARGS,
            str(target),
            timeout_seconds=cls._TIMEOUT_SECONDS,
            error=VideoRemuxError,
        )
