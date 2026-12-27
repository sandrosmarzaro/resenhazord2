import tempfile
from pathlib import Path
from typing import ClassVar

from bot.data.media.ffmpeg import FFMPEG_TIMEOUT_SECONDS
from bot.domain.exceptions import StickerAudioError
from bot.domain.services.sticker.video_sticker_encoder import VideoStickerEncoder
from bot.ports.outside.process_port import ProcessPort


class StickerAudio:
    # A video's soundtrack, cut like its sticker, as the ogg/opus WhatsApp's own audio
    # stickers carry.
    _PROBE_ARGS: ClassVar[tuple[str, ...]] = (
        '-select_streams',
        'a:0',
        '-show_entries',
        'stream=index',
        '-of',
        'csv=p=0',
    )
    _ENCODE_ARGS: ClassVar[tuple[str, ...]] = (
        '-map',
        '0:a:0',
        '-ac',
        '1',
        '-ar',
        '48000',
        '-c:a',
        'libopus',
        '-b:a',
        '64k',
        # A phone's AAC track starts with priming samples that ffmpeg carries into the
        # ogg as negative timestamps, and Android won't play the sticker's sound then.
        '-avoid_negative_ts',
        'make_zero',
        '-f',
        'ogg',
        'pipe:1',
    )

    def __init__(self, run_process: ProcessPort) -> None:
        self._run_process = run_process

    async def from_video(
        self, video: bytes, seconds: int = VideoStickerEncoder.MAX_VIDEO_DURATION
    ) -> bytes | None:
        # A file, not stdin: an mp4 keeps its index at the end, which a pipe can't seek to.
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'input'
            source.write_bytes(video)
            probed = await self._run(
                'ffprobe', *VideoStickerEncoder.INPUT_ARGS, '-i', str(source), *self._PROBE_ARGS
            )
            if not probed.strip():
                return None
            return await self._run(
                'ffmpeg',
                *VideoStickerEncoder.INPUT_ARGS,
                '-i',
                str(source),
                '-t',
                str(seconds),
                *self._ENCODE_ARGS,
            )

    async def _run(self, *args: str) -> bytes:
        output, _ = await self._run_process(
            args[0],
            '-v',
            'error',
            *args[1:],
            timeout_seconds=FFMPEG_TIMEOUT_SECONDS,
            error=StickerAudioError,
        )
        return output
