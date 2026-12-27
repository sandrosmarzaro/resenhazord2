import tempfile
from contextlib import suppress
from pathlib import Path
from typing import ClassVar

from bot.data.media.ffmpeg import FFMPEG_TIMEOUT_SECONDS
from bot.domain.exceptions import StickerVideoError
from bot.ports.outside.process_port import ProcessPort


class StickerVideo:
    # An audio sticker plays its animation in a loop for as long as its audio lasts.
    # Rebuild that as an mp4 WhatsApp plays with sound.
    # WhatsApp's own audio stickers carry a bit over a minute of audio (60.5s seen).
    _MAX_SECONDS: ClassVar[int] = 65
    # Any member's sticker supplies these files: a crafted one can be an hls or concat
    # playlist that makes ffmpeg fetch URLs or read local files. ffmpeg binds input
    # options to the next -i only, so each input carries its own whitelist.
    _FRAMES_INPUT_ARGS: ClassVar[tuple[str, ...]] = (
        '-protocol_whitelist',
        'file',
        '-format_whitelist',
        'gif,image2',
    )
    _AUDIO_INPUT_ARGS: ClassVar[tuple[str, ...]] = (
        '-protocol_whitelist',
        'file',
        '-format_whitelist',
        'ogg',
        '-f',
        'ogg',
    )
    _ANIMATION_ARGS: ClassVar[tuple[str, ...]] = ('-stream_loop', '-1', '-f', 'gif')
    _STILL_ARGS: ClassVar[tuple[str, ...]] = ('-loop', '1', '-f', 'image2')
    _SOUND_ARGS: ClassVar[tuple[str, ...]] = (
        '-map',
        '0:v',
        '-map',
        '1:a',
        '-shortest',
        '-c:a',
        'aac',
    )
    _VIDEO_ARGS: ClassVar[tuple[str, ...]] = (
        # yuv420p, the pixel format every player decodes, needs even dimensions.
        '-vf',
        'scale=trunc(iw/2)*2:trunc(ih/2)*2',
        '-c:v',
        'libx264',
        # The core node is a 1/8 OCPU VM: trade size for encode time.
        '-preset',
        'veryfast',
        '-pix_fmt',
        'yuv420p',
        '-movflags',
        '+faststart',
    )

    def __init__(self, run_process: ProcessPort) -> None:
        self._run_process = run_process

    async def render(self, frames: bytes, audio: bytes, *, animated: bool) -> bytes:
        frames_args = self._ANIMATION_ARGS if animated else self._STILL_ARGS
        # Files, not pipes: a looped input is read again from the start, and faststart
        # seeks back to move the index to the front.
        with tempfile.TemporaryDirectory() as directory:
            frames_path = Path(directory) / ('frames.gif' if animated else 'frames.png')
            audio_path = Path(directory) / 'audio.ogg'
            frames_path.write_bytes(frames)
            audio_path.write_bytes(audio)
            seconds = await self._seconds(audio_path)
            return await self._encode(
                Path(directory),
                *self._FRAMES_INPUT_ARGS,
                *frames_args,
                '-i',
                str(frames_path),
                *self._AUDIO_INPUT_ARGS,
                '-i',
                str(audio_path),
                *self._SOUND_ARGS,
                '-t',
                str(seconds),
            )

    # WhatsApp sends a gifPlayback video only as an mp4: GIF bytes show as a broken file.
    # Played once, since WhatsApp loops a gifPlayback video by itself.
    async def silent(self, gif: bytes) -> bytes:
        with tempfile.TemporaryDirectory() as directory:
            frames_path = Path(directory) / 'frames.gif'
            frames_path.write_bytes(gif)
            return await self._encode(
                Path(directory),
                *self._FRAMES_INPUT_ARGS,
                '-f',
                'gif',
                '-i',
                str(frames_path),
                '-an',
            )

    # On a busy machine -shortest alone lets the looped frames run seconds past the audio.
    async def _seconds(self, audio: Path) -> float:
        only_duration = ('-show_entries', 'format=duration', '-of', 'csv=p=0')
        probed = await self._run('ffprobe', *self._AUDIO_INPUT_ARGS, *only_duration, str(audio))
        with suppress(ValueError):
            return min(float(probed), self._MAX_SECONDS)
        return self._MAX_SECONDS

    async def _encode(self, directory: Path, *args: str) -> bytes:
        target = directory / 'video.mp4'
        await self._run('ffmpeg', *args, *self._VIDEO_ARGS, str(target))
        return target.read_bytes()

    async def _run(self, program: str, *args: str) -> bytes:
        output, _ = await self._run_process(
            program,
            '-v',
            'error',
            *args,
            timeout_seconds=FFMPEG_TIMEOUT_SECONDS,
            error=StickerVideoError,
        )
        return output
