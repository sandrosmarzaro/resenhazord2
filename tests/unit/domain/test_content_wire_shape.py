import json
from pathlib import Path

import pytest

from bot.domain.models.contents.audio_content import AudioBufferContent, AudioContent
from bot.domain.models.contents.image_content import ImageBufferContent, ImageContent
from bot.domain.models.contents.video_content import (
    VideoBufferContent,
    VideoContent,
    VideoFileContent,
)

THUMBNAIL = b'\xff\xd8jpeg'
MENTIONS = ['a@s.whatsapp.net']


# The gateway's ReplyDeserializer reads these bytes: the queue contract, key order included.
class TestWireShape:
    @pytest.mark.parametrize(
        ('content', 'wire'),
        [
            (
                VideoContent(url='https://x/v.mp4'),
                '{"type": "video", "url": "https://x/v.mp4", "view_once": true}',
            ),
            (
                VideoContent(
                    url='https://x/v.mp4',
                    caption='Gato',
                    view_once=False,
                    jpeg_thumbnail=THUMBNAIL,
                    thumbnail_url='https://x/v.jpg',
                ),
                (
                    '{"type": "video", "url": "https://x/v.mp4", "view_once": false,'
                    ' "caption": "Gato", "jpeg_thumbnail": "/9hqcGVn"}'
                ),
            ),
            (
                VideoBufferContent(data=b'mp4'),
                '{"type": "video_buffer", "view_once": true}',
            ),
            (
                VideoBufferContent(
                    data=b'mp4',
                    caption='Gato',
                    view_once=False,
                    gif_playback=True,
                    mentions=MENTIONS,
                    jpeg_thumbnail=THUMBNAIL,
                ),
                (
                    '{"type": "video_buffer", "view_once": false, "gif_playback": true,'
                    ' "caption": "Gato", "mentions": ["a@s.whatsapp.net"],'
                    ' "jpeg_thumbnail": "/9hqcGVn"}'
                ),
            ),
            (
                VideoFileContent(Path('/spool/abc')),
                '{"type": "video_buffer", "view_once": true}',
            ),
            (
                VideoFileContent(
                    Path('/spool/abc'),
                    caption='Gato',
                    view_once=False,
                    gif_playback=True,
                    mentions=MENTIONS,
                    jpeg_thumbnail=THUMBNAIL,
                ),
                (
                    '{"type": "video_buffer", "view_once": false, "gif_playback": true,'
                    ' "caption": "Gato", "mentions": ["a@s.whatsapp.net"],'
                    ' "jpeg_thumbnail": "/9hqcGVn"}'
                ),
            ),
            (
                ImageContent(url='https://x/i.jpg'),
                '{"type": "image", "url": "https://x/i.jpg", "view_once": true}',
            ),
            (
                ImageContent(url='https://x/i.jpg', caption='Gato', view_once=False),
                (
                    '{"type": "image", "url": "https://x/i.jpg", "view_once": false,'
                    ' "caption": "Gato"}'
                ),
            ),
            (
                ImageBufferContent(data=b'jpg'),
                '{"type": "image_buffer", "view_once": true}',
            ),
            (
                ImageBufferContent(data=b'jpg', caption='Gato', view_once=False),
                '{"type": "image_buffer", "view_once": false, "caption": "Gato"}',
            ),
            (
                AudioContent(url='https://x/a.mp3'),
                (
                    '{"type": "audio", "url": "https://x/a.mp3", "view_once": true,'
                    ' "mimetype": "audio/mp4"}'
                ),
            ),
            (
                AudioContent(url='https://x/a.mp3', view_once=False, mimetype='audio/mpeg'),
                (
                    '{"type": "audio", "url": "https://x/a.mp3", "view_once": false,'
                    ' "mimetype": "audio/mpeg"}'
                ),
            ),
            (
                AudioBufferContent(data=b'mp3'),
                '{"type": "audio_buffer", "mimetype": "audio/mp4"}',
            ),
            (
                AudioBufferContent(data=b'ogg', mimetype='audio/ogg; codecs=opus'),
                '{"type": "audio_buffer", "mimetype": "audio/ogg; codecs=opus"}',
            ),
        ],
    )
    def test_serializes_byte_for_byte(self, content, wire):
        assert json.dumps(content.to_dict()) == wire
