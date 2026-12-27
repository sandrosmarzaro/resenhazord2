from pathlib import Path
from typing import ClassVar

from bot.data.media.ffmpeg import FFMPEG_TIMEOUT_SECONDS
from bot.domain.exceptions import VideoRemuxError
from bot.ports.outside.process_port import ProcessPort


class Mp4Remux:
    # WhatsApp shows "something is wrong with the video file" for some valid mp4s
    # (RedGifs: M4V brand, no edit list on a B-frame track, edts after mdia). Copying
    # the streams into a fresh ffmpeg mp4 fixes it without re-encoding.
    _INPUT_ARGS: ClassVar[tuple[str, ...]] = (
        '-protocol_whitelist',
        'file',
        '-format_whitelist',
        'mov',
    )
    _REMUX_ARGS: ClassVar[tuple[str, ...]] = ('-c', 'copy', '-movflags', '+faststart')

    def __init__(self, run_process: ProcessPort) -> None:
        self._run_process = run_process

    async def remux(self, source: Path, target: Path) -> None:
        # Files both ways, never bytes: faststart seeks back to move the index to the
        # front, and a 100 MiB video stays on disk (#437).
        await self._run_process(
            'ffmpeg',
            '-v',
            'error',
            *self._INPUT_ARGS,
            '-i',
            str(source),
            *self._REMUX_ARGS,
            str(target),
            timeout_seconds=FFMPEG_TIMEOUT_SECONDS,
            error=VideoRemuxError,
        )
