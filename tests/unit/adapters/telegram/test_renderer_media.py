from pathlib import Path

from bot.domain.models.contents.audio_content import AudioContent
from bot.domain.models.contents.image_content import ImageContent
from bot.domain.models.contents.message import Buffer, MediaUrl, SpooledFile
from bot.domain.models.contents.raw_content import RawContent
from bot.domain.models.contents.sticker_content import StickerContent
from bot.domain.models.contents.video_content import VideoContent
from bot.ports.platform.telegram_port import TelegramKind, TelegramOutbound
from tests.unit.adapters.telegram.conftest import render


class TestImage:
    def test_url_photo_with_caption(self, renderer):
        outbounds = render(renderer, ImageContent(MediaUrl('https://x/y.png'), caption='*cap*'))

        assert len(outbounds) == 1
        assert outbounds[0].kind == TelegramKind.PHOTO
        assert outbounds[0].url == 'https://x/y.png'
        assert outbounds[0].text == '<b>cap</b>'

    def test_buffer_photo_has_filename(self, renderer):
        outbounds = render(renderer, ImageContent(Buffer(b'bytes'), caption='cap'))

        assert outbounds[0].kind == TelegramKind.PHOTO
        assert outbounds[0].buffer == b'bytes'
        assert outbounds[0].filename == 'image.png'

    def test_caption_overflow_splits(self, renderer):
        caption = 'x' * (renderer.MAX_CAPTION_LENGTH + 1)

        outbounds = render(renderer, ImageContent(MediaUrl('https://x/y.png'), caption=caption))

        assert len(outbounds) == 2
        assert outbounds[0].kind == TelegramKind.PHOTO
        assert outbounds[0].text is None
        assert outbounds[1].kind == TelegramKind.TEXT
        assert outbounds[1].text == caption

    def test_caption_overflow_beyond_text_limit_splits_into_chunks(self, renderer):
        caption = 'x' * (renderer.MAX_TEXT_LENGTH + 1)

        outbounds = render(renderer, ImageContent(MediaUrl('https://x/y.png'), caption=caption))

        assert [outbound.text for outbound in outbounds[1:]] == [
            'x' * renderer.MAX_TEXT_LENGTH,
            'x',
        ]


class TestVideo:
    def test_url_video(self, renderer):
        outbounds = render(renderer, VideoContent(MediaUrl('https://x/y.mp4'), caption='cap'))

        assert outbounds[0].kind == TelegramKind.VIDEO
        assert outbounds[0].url == 'https://x/y.mp4'

    def test_buffer_video(self, renderer):
        outbounds = render(renderer, VideoContent(Buffer(b'bytes')))

        assert outbounds[0].kind == TelegramKind.VIDEO
        assert outbounds[0].filename == 'video.mp4'

    def test_gif_playback_routes_to_animation(self, renderer):
        outbounds = render(renderer, VideoContent(Buffer(b'bytes'), gif_playback=True))

        assert outbounds[0].kind == TelegramKind.ANIMATION


class TestVideoFile:
    SPOOLED = Path('/spool/video')

    def test_uploads_the_spooled_file(self, renderer):
        outbounds = render(renderer, VideoContent(SpooledFile(self.SPOOLED), caption='cap'))

        assert outbounds == [
            TelegramOutbound(
                kind=TelegramKind.VIDEO,
                chat_id=outbounds[0].chat_id,
                text='cap',
                filename='video.mp4',
                path=self.SPOOLED,
            )
        ]

    def test_gif_playback_routes_to_animation(self, renderer):
        outbounds = render(renderer, VideoContent(SpooledFile(self.SPOOLED), gif_playback=True))

        assert outbounds[0].kind == TelegramKind.ANIMATION


class TestAudio:
    def test_url_audio(self, renderer):
        outbounds = render(renderer, AudioContent(MediaUrl('https://x/y.mp3')))

        assert outbounds[0].kind == TelegramKind.AUDIO
        assert outbounds[0].url == 'https://x/y.mp3'

    def test_audio_buffer_default_is_audio(self, renderer):
        outbounds = render(renderer, AudioContent(Buffer(b'bytes')))

        assert outbounds[0].kind == TelegramKind.AUDIO
        assert outbounds[0].filename == 'audio.mp3'

    def test_audio_ogg_buffer_is_voice(self, renderer):
        outbounds = render(
            renderer, AudioContent(Buffer(b'bytes'), mimetype='audio/ogg; codecs=opus')
        )

        assert outbounds[0].kind == TelegramKind.VOICE
        assert outbounds[0].filename == 'audio.ogg'


class TestSticker:
    def test_sticker_from_buffer(self, renderer):
        outbounds = render(renderer, StickerContent(data=b'bytes'))

        assert outbounds[0].kind == TelegramKind.STICKER
        assert outbounds[0].buffer == b'bytes'
        assert outbounds[0].filename == 'sticker.webp'


class TestRaw:
    def test_video_dict_routes_to_video(self, renderer):
        outbounds = render(
            renderer, RawContent(content={'video': {'url': 'https://x/y.mp4'}, 'caption': '*cap*'})
        )

        assert outbounds[0].kind == TelegramKind.VIDEO
        assert outbounds[0].url == 'https://x/y.mp4'
        assert outbounds[0].text == '<b>cap</b>'

    def test_image_dict_routes_to_photo(self, renderer):
        outbounds = render(renderer, RawContent(content={'image': {'url': 'https://x/y.png'}}))

        assert outbounds[0].kind == TelegramKind.PHOTO
        assert outbounds[0].url == 'https://x/y.png'

    def test_unknown_dict_falls_back_to_unsupported(self, renderer):
        outbounds = render(renderer, RawContent(content={'unexpected': {}}))

        assert outbounds[0].kind == TelegramKind.TEXT
        assert outbounds[0].text == renderer.UNSUPPORTED_MESSAGE

    def test_image_with_gif_playback_renders_as_animation(self, renderer):
        outbounds = render(
            renderer,
            RawContent(content={'image': {'url': 'https://x/y.gif'}, 'gifPlayback': True}),
        )

        assert outbounds[0].kind == TelegramKind.ANIMATION
        assert outbounds[0].url == 'https://x/y.gif'

    def test_video_with_gif_playback_renders_as_animation(self, renderer):
        outbounds = render(
            renderer,
            RawContent(content={'video': {'url': 'https://x/y.mp4'}, 'gifPlayback': True}),
        )

        assert outbounds[0].kind == TelegramKind.ANIMATION
