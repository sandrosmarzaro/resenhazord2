import json
from pathlib import Path

import pytest

from bot.domain.models.contents.audio_content import AudioContent
from bot.domain.models.contents.image_content import ImageContent
from bot.domain.models.contents.message import Buffer, MediaUrl, SpooledFile
from bot.domain.models.contents.video_content import VideoContent

THUMBNAIL = b'\xff\xd8jpeg'
MENTIONS = ['a@s.whatsapp.net']


# The gateway's ReplyDeserializer reads these bytes: the queue contract, key order included.
class TestWireShape:
    @pytest.mark.parametrize(
        ('content', 'wire'),
        [
            (
                VideoContent(MediaUrl('https://x/v.mp4')),
                '{"type": "video", "url": "https://x/v.mp4", "view_once": true}',
            ),
            (
                VideoContent(
                    MediaUrl('https://x/v.mp4'),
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
                VideoContent(Buffer(b'mp4')),
                '{"type": "video_buffer", "view_once": true}',
            ),
            (
                VideoContent(
                    Buffer(b'mp4'),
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
                VideoContent(SpooledFile(Path('/spool/abc'))),
                '{"type": "video_buffer", "view_once": true}',
            ),
            (
                VideoContent(
                    SpooledFile(Path('/spool/abc')),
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
                ImageContent(MediaUrl('https://x/i.jpg')),
                '{"type": "image", "url": "https://x/i.jpg", "view_once": true}',
            ),
            (
                ImageContent(MediaUrl('https://x/i.jpg'), caption='Gato', view_once=False),
                (
                    '{"type": "image", "url": "https://x/i.jpg", "view_once": false,'
                    ' "caption": "Gato"}'
                ),
            ),
            (
                ImageContent(Buffer(b'jpg')),
                '{"type": "image_buffer", "view_once": true}',
            ),
            (
                ImageContent(Buffer(b'jpg'), caption='Gato', view_once=False),
                '{"type": "image_buffer", "view_once": false, "caption": "Gato"}',
            ),
            (
                AudioContent(MediaUrl('https://x/a.mp3')),
                (
                    '{"type": "audio", "url": "https://x/a.mp3", "view_once": true,'
                    ' "mimetype": "audio/mp4"}'
                ),
            ),
            (
                AudioContent(MediaUrl('https://x/a.mp3'), view_once=False, mimetype='audio/mpeg'),
                (
                    '{"type": "audio", "url": "https://x/a.mp3", "view_once": false,'
                    ' "mimetype": "audio/mpeg"}'
                ),
            ),
            (
                AudioContent(Buffer(b'mp3')),
                '{"type": "audio_buffer", "mimetype": "audio/mp4"}',
            ),
            (
                AudioContent(Buffer(b'ogg'), mimetype='audio/ogg; codecs=opus'),
                '{"type": "audio_buffer", "mimetype": "audio/ogg; codecs=opus"}',
            ),
        ],
    )
    def test_serializes_byte_for_byte(self, content, wire):
        assert json.dumps(content.to_dict()) == wire


class TestBuffer:
    @pytest.mark.parametrize(
        ('content', 'buffer'),
        [
            (VideoContent(MediaUrl('https://x/v.mp4')), None),
            (VideoContent(Buffer(b'mp4')), b'mp4'),
            (VideoContent(SpooledFile(Path('/spool/abc'))), None),
            (ImageContent(MediaUrl('https://x/i.jpg')), None),
            (ImageContent(Buffer(b'jpg')), b'jpg'),
            (AudioContent(MediaUrl('https://x/a.mp3')), None),
            (AudioContent(Buffer(b'mp3')), b'mp3'),
        ],
    )
    def test_is_the_bytes_only_a_buffered_source_holds(self, content, buffer):
        assert content.buffer == buffer
