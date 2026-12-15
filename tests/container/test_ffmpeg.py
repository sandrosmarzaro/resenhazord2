import io

import pytest
from PIL import Image

pytestmark = pytest.mark.container

# A 2 s clip made by the image's own ffmpeg, as a member's phone video would arrive.
MAKE_CLIP = """
import subprocess
subprocess.run(
    ['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=duration=2:size=320x240:rate=15',
     '-pix_fmt', 'yuv420p', '/tmp/clip.mp4'],
    check=True,
)
clip = open('/tmp/clip.mp4', 'rb').read()
"""


class TestVideoSticker:
    def test_video_becomes_an_animated_sticker(self, core_container) -> None:
        code = MAKE_CLIP + (
            'import asyncio, sys\n'
            'from bot.domain.services.sticker_creator import StickerCreator\n'
            'sys.stdout.buffer.write(asyncio.run(StickerCreator.create(clip)))\n'
        )

        sticker = Image.open(io.BytesIO(core_container.python(code)))

        assert (sticker.format, sticker.size, sticker.is_animated) == ('WEBP', (512, 512), True)
