import io

import pytest
from PIL import Image

pytestmark = pytest.mark.container

# A 2 s clip with sound and a GIF, made by the image's own ffmpeg, as a member's phone
# would send them. Each snippet below runs after this one, inside the core image.
MAKE_MEDIA = """
import asyncio, subprocess, sys
from pathlib import Path
from bot.infrastructure.outside.child_process import run_process

def make(*args):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', *args], check=True)

make('-f', 'lavfi', '-i', 'testsrc=duration=2:size=320x240:rate=15',
     '-f', 'lavfi', '-i', 'sine=frequency=440:duration=2',
     '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest', '/tmp/clip.mp4')
make('-i', '/tmp/clip.mp4', '-vf', 'scale=64:-1', '/tmp/clip.gif')
clip = Path('/tmp/clip.mp4').read_bytes()
gif = Path('/tmp/clip.gif').read_bytes()
"""
OGG_MAGIC = b'OggS'
JPEG_MAGIC = b'\xff\xd8'
MP4_BRAND_BOX = b'ftyp'
MP4_BRAND_SLICE = slice(4, 8)


def run(core_container, snippet: str) -> bytes:
    return core_container.python(MAKE_MEDIA + snippet)


class TestVideoSticker:
    def test_video_becomes_an_animated_sticker(self, core_container) -> None:
        snippet = """
from bot.domain.services.sticker.sticker_creator import StickerCreator
sys.stdout.buffer.write(asyncio.run(StickerCreator(run_process).create(clip)))
"""

        sticker = Image.open(io.BytesIO(run(core_container, snippet)))

        assert (sticker.format, sticker.size, sticker.is_animated) == ('WEBP', (512, 512), True)


class TestStickerAudio:
    def test_video_soundtrack_becomes_ogg(self, core_container) -> None:
        snippet = """
from bot.domain.services.sticker.sticker_audio import StickerAudio
sys.stdout.buffer.write(asyncio.run(StickerAudio(run_process).from_video(clip)))
"""

        audio = run(core_container, snippet)

        assert audio.startswith(OGG_MAGIC)


class TestStickerVideo:
    def test_animation_with_audio_becomes_mp4(self, core_container) -> None:
        snippet = """
from bot.domain.services.sticker.sticker_audio import StickerAudio
from bot.domain.services.sticker.sticker_video import StickerVideo
audio = asyncio.run(StickerAudio(run_process).from_video(clip))
sys.stdout.buffer.write(asyncio.run(StickerVideo(run_process).render(gif, audio, animated=True)))
"""

        video = run(core_container, snippet)

        assert video[MP4_BRAND_SLICE] == MP4_BRAND_BOX

    def test_gif_becomes_silent_mp4(self, core_container) -> None:
        snippet = """
from bot.domain.services.sticker.sticker_video import StickerVideo
sys.stdout.buffer.write(asyncio.run(StickerVideo(run_process).silent(gif)))
"""

        video = run(core_container, snippet)

        assert video[MP4_BRAND_SLICE] == MP4_BRAND_BOX


class TestVoiceNote:
    def test_status_audio_becomes_ogg_opus(self, core_container) -> None:
        snippet = """
from bot.domain.models.contents.message import AudioContent, BotMessage, Buffer
from bot.adapters.whatsapp.voice_note import VoiceNote
message = BotMessage('jid', AudioContent(Buffer(clip)), group_status=True)
sys.stdout.buffer.write(asyncio.run(VoiceNote.for_status(message)).content.buffer)
"""

        audio = run(core_container, snippet)

        assert audio.startswith(OGG_MAGIC)


class TestVideoThumbnail:
    def test_video_gets_a_jpeg_thumbnail(self, core_container) -> None:
        snippet = """
from bot.domain.models.contents.message import Buffer, BotMessage, VideoContent
from bot.adapters.whatsapp.video_thumbnail import VideoThumbnail
message = BotMessage('jid', VideoContent(Buffer(clip)))
asyncio.run(VideoThumbnail.attach(message))
sys.stdout.buffer.write(message.content.jpeg_thumbnail)
"""

        thumbnail = run(core_container, snippet)

        assert thumbnail.startswith(JPEG_MAGIC)


class TestMp4Remux:
    def test_video_is_remuxed_into_a_fresh_mp4(self, core_container) -> None:
        snippet = """
from bot.domain.services.media.mp4_remux import Mp4Remux
asyncio.run(Mp4Remux(run_process).remux(Path('/tmp/clip.mp4'), Path('/tmp/remuxed.mp4')))
sys.stdout.buffer.write(Path('/tmp/remuxed.mp4').read_bytes())
"""

        video = run(core_container, snippet)

        assert video[MP4_BRAND_SLICE] == MP4_BRAND_BOX
