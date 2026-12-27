import base64
from pathlib import Path

from bot.domain.models.contents.message import Buffer, MediaUrl, SpooledFile
from bot.domain.models.contents.video_content import VideoContent

THUMBNAIL = b'\xff\xd8jpeg'


class TestVideoThumbnail:
    def test_url_video_carries_the_thumbnail_as_base64(self):
        content = VideoContent(MediaUrl('https://x/v.mp4'), jpeg_thumbnail=THUMBNAIL)

        assert content.to_dict()['jpeg_thumbnail'] == base64.b64encode(THUMBNAIL).decode()

    def test_url_video_without_a_thumbnail_leaves_the_key_out(self):
        content = VideoContent(MediaUrl('https://x/v.mp4'))

        assert 'jpeg_thumbnail' not in content.to_dict()

    def test_buffer_video_carries_the_thumbnail_as_base64(self):
        content = VideoContent(Buffer(b'mp4'), jpeg_thumbnail=THUMBNAIL)

        assert content.to_dict()['jpeg_thumbnail'] == base64.b64encode(THUMBNAIL).decode()

    def test_buffer_video_without_a_thumbnail_leaves_the_key_out(self):
        content = VideoContent(Buffer(b'mp4'))

        assert 'jpeg_thumbnail' not in content.to_dict()


class TestVideoFile:
    def test_goes_to_the_gateway_as_a_video_buffer_without_its_bytes(self):
        content = VideoContent(SpooledFile(Path('/spool/abc')))

        assert content.to_dict() == {'type': 'video_buffer', 'view_once': True}

    def test_carries_its_caption_gif_flag_and_mentions(self):
        content = VideoContent(
            SpooledFile(Path('/spool/abc')),
            caption='Gato',
            gif_playback=True,
            mentions=['a@s.whatsapp.net'],
        )

        assert content.to_dict() == {
            'type': 'video_buffer',
            'view_once': True,
            'gif_playback': True,
            'caption': 'Gato',
            'mentions': ['a@s.whatsapp.net'],
        }
