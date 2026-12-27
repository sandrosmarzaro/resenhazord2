import tempfile
from pathlib import Path
from typing import ClassVar

from bot.data.media.ffmpeg import FFMPEG_TIMEOUT_SECONDS
from bot.domain.exceptions import VoiceNoteError
from bot.domain.models.contents.message import AudioContent, BotMessage, Buffer
from bot.infrastructure.outside.child_process import run_process
from bot.infrastructure.outside.http_client import HttpClient


class VoiceNote:
    # A group status carries audio only as a voice note, and WhatsApp plays a voice
    # note only as ogg/opus: any other format shows "something is wrong with the file".
    MIMETYPE: ClassVar[str] = 'audio/ogg; codecs=opus'
    # Any member can hand ffmpeg a file: cap how much of it is read and how long it runs.
    _MAX_SECONDS: ClassVar[int] = 600
    # A crafted "audio" can be an hls or concat playlist that makes ffmpeg fetch URLs
    # or read local files: open only the input file, as one of the audio containers.
    _INPUT_ARGS: ClassVar[tuple[str, ...]] = (
        '-protocol_whitelist',
        'file',
        '-format_whitelist',
        'mp3,ogg,mov,wav,aac,flac,matroska,amr',
    )
    _ENCODE_ARGS: ClassVar[tuple[str, ...]] = (
        '-t',
        str(_MAX_SECONDS),
        '-vn',
        '-ac',
        '1',
        '-ar',
        '48000',
        '-c:a',
        'libopus',
        '-b:a',
        '64k',
        '-f',
        'ogg',
        'pipe:1',
    )

    @classmethod
    async def for_status(cls, message: BotMessage) -> BotMessage:
        content = message.content
        if not message.group_status or not isinstance(content, AudioContent):
            return message
        match content.source:
            case Buffer(data=data):
                audio = data
            case linked:
                audio = await HttpClient.get_buffer(linked.url)
        message.content = AudioContent(Buffer(await cls._encode(audio)), mimetype=cls.MIMETYPE)
        return message

    @classmethod
    async def _encode(cls, audio: bytes) -> bytes:
        # A file, not stdin: an mp4 keeps its index at the end, which a pipe can't seek to.
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'input'
            source.write_bytes(audio)
            output, _ = await run_process(
                'ffmpeg',
                '-v',
                'error',
                *cls._INPUT_ARGS,
                '-i',
                str(source),
                *cls._ENCODE_ARGS,
                timeout_seconds=FFMPEG_TIMEOUT_SECONDS,
                error=VoiceNoteError,
            )
        return output
