import asyncio
from http import HTTPStatus
from pathlib import Path

import aiohttp
import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from structlog.testing import capture_logs

from bot.adapters.discord.renderer import DiscordResponseRenderer
from bot.domain.models.contents.audio_content import AudioContent
from bot.domain.models.contents.image_content import ImageContent
from bot.domain.models.contents.message import BotMessage, Buffer, MediaUrl, SpooledFile
from bot.domain.models.contents.raw_content import RawContent
from bot.domain.models.contents.sticker_content import StickerContent
from bot.domain.models.contents.text_content import TextContent
from bot.domain.models.contents.video_content import VideoContent


def make_message(content) -> BotMessage:
    return BotMessage(jid='test-jid', content=content)


@pytest.fixture
def renderer():
    return DiscordResponseRenderer()


class TestRenderText:
    def test_short_text_returns_embed(self, renderer):
        msg = make_message(TextContent(text='hello'))

        reply = renderer.render(msg)

        assert reply.embed is not None
        assert reply.embed.description == 'hello'

    def test_long_text_returns_embed(self, renderer):
        text = 'x' * 2001
        msg = make_message(TextContent(text=text))

        reply = renderer.render(msg)

        assert reply.text is None
        assert reply.embed is not None
        assert len(reply.embed.description) <= 4096

    def test_exactly_2000_chars_returns_embed(self, renderer):
        text = 'x' * 2000
        msg = make_message(TextContent(text=text))

        reply = renderer.render(msg)

        assert reply.embed is not None
        assert reply.embed.description == text


class TestRenderImage:
    def test_sets_embed_image_url(self, renderer):
        msg = make_message(ImageContent(MediaUrl('https://example.com/img.jpg')))

        reply = renderer.render(msg)

        assert reply.text is None
        assert reply.file is None
        assert reply.embed is not None
        assert reply.embed.image.url == 'https://example.com/img.jpg'

    def test_caption_as_description(self, renderer):
        msg = make_message(
            ImageContent(MediaUrl('https://example.com/img.jpg'), caption='My caption')
        )

        reply = renderer.render(msg)

        assert reply.embed.description == 'My caption'

    def test_no_caption_no_description(self, renderer):
        msg = make_message(ImageContent(MediaUrl('https://example.com/img.jpg')))

        reply = renderer.render(msg)

        assert reply.embed.description is None


class TestRenderImageBuffer:
    def test_creates_file_and_embed(self, renderer):
        msg = make_message(ImageContent(Buffer(b'fake-image')))

        reply = renderer.render(msg)

        assert reply.file is not None
        assert reply.file.filename == 'image.png'
        assert reply.embed is not None
        assert reply.embed.image.url == 'attachment://image.png'

    def test_caption_as_description(self, renderer):
        msg = make_message(ImageContent(Buffer(b'img'), caption='A caption'))

        reply = renderer.render(msg)

        assert reply.embed.description == 'A caption'


class TestRenderVideo:
    def test_url_as_text(self, renderer):
        msg = make_message(VideoContent(MediaUrl('https://example.com/video.mp4')))

        reply = renderer.render(msg)

        assert reply.text == 'https://example.com/video.mp4'
        assert reply.file is None
        assert reply.embed is None

    def test_caption_prepended(self, renderer):
        msg = make_message(
            VideoContent(MediaUrl('https://example.com/video.mp4'), caption='Watch this')
        )

        reply = renderer.render(msg)

        assert reply.text == 'Watch this\n\nhttps://example.com/video.mp4'


class TestRenderVideoBuffer:
    def test_creates_file(self, renderer):
        msg = make_message(VideoContent(Buffer(b'fake-video')))

        reply = renderer.render(msg)

        assert reply.file is not None
        assert reply.file.filename == 'video.mp4'

    def test_caption_as_text(self, renderer):
        msg = make_message(VideoContent(Buffer(b'video'), caption='Caption'))

        reply = renderer.render(msg)

        assert reply.text == 'Caption'

    def test_no_caption_no_text(self, renderer):
        msg = make_message(VideoContent(Buffer(b'video')))

        reply = renderer.render(msg)

        assert reply.text is None


class TestRenderVideoFile:
    @pytest.fixture
    def spooled(self, tmp_path):
        path = tmp_path / 'video'
        path.write_bytes(b'spooled-video')
        return path

    def test_uploads_the_spooled_file_without_reading_it(self, renderer, spooled, mocker):
        read = mocker.spy(Path, 'read_bytes')

        reply = renderer.render(make_message(VideoContent(SpooledFile(spooled), caption='Caption')))

        read.assert_not_called()
        assert (reply.text, reply.file.filename, reply.file.fp.name) == (
            'Caption',
            'video.mp4',
            str(spooled),
        )
        reply.file.close()

    def test_removes_the_file_from_the_spool_while_the_upload_still_reads_it(
        self, renderer, spooled
    ):
        reply = renderer.render(make_message(VideoContent(SpooledFile(spooled))))

        assert (spooled.exists(), reply.file.fp.read()) == (False, b'spooled-video')
        reply.file.close()


class TestRenderAudio:
    def test_url_as_text(self, renderer):
        msg = make_message(AudioContent(MediaUrl('https://example.com/audio.mp3')))

        reply = renderer.render(msg)

        assert reply.text == 'https://example.com/audio.mp3'
        assert reply.file is None


class TestRenderAudioBuffer:
    def test_creates_file(self, renderer):
        msg = make_message(AudioContent(Buffer(b'fake-audio')))

        reply = renderer.render(msg)

        assert reply.file is not None
        assert reply.file.filename == 'audio.mp4'
        assert reply.text is None

    def test_an_mpeg_buffer_is_an_mp3_file(self, renderer):
        msg = make_message(AudioContent(Buffer(b'fake-audio'), mimetype='audio/mpeg'))

        reply = renderer.render(msg)

        assert reply.file.filename == 'audio.mp3'


class TestRenderAsync:
    @pytest.mark.anyio
    async def test_non_audio_uses_sync_render(self, renderer):
        msg = make_message(TextContent(text='hello'))

        reply = await renderer.render_async(msg)

        assert reply.embed is not None
        assert reply.embed.description == 'hello'

    @pytest.mark.anyio
    async def test_audio_content_downloads_and_returns_file(self, renderer, mocker):
        mock_data = b'fake-audio-bytes'
        mock_resp = mocker.AsyncMock()
        mock_resp.status = 200
        mock_resp.read = mocker.AsyncMock(return_value=mock_data)
        mock_resp.__aenter__ = mocker.AsyncMock(return_value=mock_resp)
        mock_resp.__aexit__ = mocker.AsyncMock(return_value=False)
        mock_session = mocker.AsyncMock()
        mock_session.get = mocker.MagicMock(return_value=mock_resp)
        mock_session.__aenter__ = mocker.AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = mocker.AsyncMock(return_value=False)
        mocker.patch(
            'bot.adapters.discord.renderer.aiohttp.ClientSession',
            return_value=mock_session,
        )

        msg = make_message(
            AudioContent(MediaUrl('https://example.com/audio.mp3'), mimetype='audio/mpeg')
        )

        reply = await renderer.render_async(msg)

        assert reply.file is not None
        assert 'audio' in reply.file.filename

    @pytest.mark.anyio
    async def test_audio_content_http_error_falls_back_to_text(self, renderer, mocker):
        mock_resp = mocker.AsyncMock()
        mock_resp.status = 403
        mock_resp.__aenter__ = mocker.AsyncMock(return_value=mock_resp)
        mock_resp.__aexit__ = mocker.AsyncMock(return_value=False)
        mock_session = mocker.AsyncMock()
        mock_session.get = mocker.MagicMock(return_value=mock_resp)
        mock_session.__aenter__ = mocker.AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = mocker.AsyncMock(return_value=False)
        mocker.patch(
            'bot.adapters.discord.renderer.aiohttp.ClientSession',
            return_value=mock_session,
        )

        msg = make_message(AudioContent(MediaUrl('https://example.com/audio.mp3')))

        reply = await renderer.render_async(msg)

        assert reply.file is None
        assert 'https://example.com/audio.mp3' in reply.text

    @pytest.mark.anyio
    async def test_audio_content_client_error_falls_back_to_text(self, renderer, mocker):
        mock_session = mocker.AsyncMock()
        mock_session.get = mocker.MagicMock(side_effect=aiohttp.ClientError('boom'))
        mock_session.__aenter__ = mocker.AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = mocker.AsyncMock(return_value=False)
        mocker.patch(
            'bot.adapters.discord.renderer.aiohttp.ClientSession',
            return_value=mock_session,
        )

        msg = make_message(AudioContent(MediaUrl('https://example.com/audio.mp3')))

        reply = await renderer.render_async(msg)

        assert reply.file is None
        assert 'https://example.com/audio.mp3' in reply.text

    def test_audio_content_isinstance_check(self, renderer):
        content = AudioContent(MediaUrl('https://example.com/audio.mp3'), mimetype='audio/mpeg')
        assert isinstance(content, AudioContent)


class TestRenderUnsupported:
    def test_sticker_returns_fallback_text(self, renderer):
        msg = make_message(StickerContent(data=b'sticker'))

        reply = renderer.render(msg)

        assert reply.text == DiscordResponseRenderer.UNSUPPORTED_MESSAGE
        assert reply.embed is None
        assert reply.file is None

    def test_raw_without_media_returns_fallback_text(self, renderer):
        msg = make_message(RawContent(content={'type': 'buttons'}))

        reply = renderer.render(msg)

        assert reply.text == DiscordResponseRenderer.UNSUPPORTED_MESSAGE


class TestRenderRaw:
    def test_raw_with_video_returns_text_url(self, renderer):
        msg = make_message(RawContent(content={'video': {'url': 'https://example.com/v.mp4'}}))

        reply = renderer.render(msg)

        assert 'https://example.com/v.mp4' in reply.text
        assert reply.embed is None

    def test_raw_video_with_caption_prepends_caption(self, renderer):
        msg = make_message(
            RawContent(content={'video': {'url': 'https://v.com/x.mp4'}, 'caption': 'Watch!'})
        )

        reply = renderer.render(msg)

        assert reply.text == 'Watch!\n\nhttps://v.com/x.mp4'

    def test_raw_with_image_returns_embed(self, renderer):
        msg = make_message(
            RawContent(content={'image': {'url': 'https://example.com/img.jpg'}, 'caption': 'Hi'})
        )

        reply = renderer.render(msg)

        assert reply.embed is not None
        assert reply.embed.image.url == 'https://example.com/img.jpg'
        assert reply.embed.description == 'Hi'

    def test_raw_image_without_caption(self, renderer):
        msg = make_message(RawContent(content={'image': {'url': 'https://example.com/img.jpg'}}))

        reply = renderer.render(msg)

        assert reply.embed is not None
        assert reply.embed.description is None


class TestRenderMany:
    def test_empty_list(self, renderer):
        assert renderer.render_many([]) == []

    def test_multiple_messages(self, renderer):
        messages = [
            make_message(TextContent(text='first')),
            make_message(TextContent(text='second')),
        ]

        replies = renderer.render_many(messages)

        assert len(replies) == 2
        assert replies[0].embed.description == 'first'
        assert replies[1].embed.description == 'second'

    def test_mixed_content_types(self, renderer):
        messages = [
            make_message(TextContent(text='caption')),
            make_message(ImageContent(Buffer(b'img'))),
        ]

        replies = renderer.render_many(messages)

        assert replies[0].embed.description == 'caption'
        assert replies[1].file is not None
        assert replies[1].embed is not None


class TestRenderManyAsync:
    @pytest.mark.anyio
    async def test_empty_list(self, renderer):
        assert await renderer.render_many_async([]) == []

    @pytest.mark.anyio
    async def test_non_audio_messages(self, renderer):
        messages = [make_message(TextContent(text='hello'))]

        replies = await renderer.render_many_async(messages)

        assert len(replies) == 1
        assert replies[0].embed.description == 'hello'


class TestRawEmptyCaption:
    def test_raw_with_empty_string_caption(self, renderer):
        raw = {'video': {'url': 'https://example.com/v.mp4'}, 'caption': ''}
        msg = make_message(RawContent(content=raw))

        reply = renderer.render(msg)

        assert reply.text == 'https://example.com/v.mp4'


class TestRenderAudioTimeout:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.fixture
    async def stalled_server(self):
        never = asyncio.Event()

        async def stall(request: web.Request) -> web.Response:
            await never.wait()
            return web.Response()

        app = web.Application()
        app.router.add_get('/audio.mp3', stall)
        async with TestServer(app) as server:
            yield server

    @pytest.mark.anyio
    async def test_audio_download_timeout_falls_back_to_text(
        self, renderer, stalled_server, mocker
    ):
        mocker.patch.object(
            DiscordResponseRenderer, 'AUDIO_DOWNLOAD_TIMEOUT', aiohttp.ClientTimeout(total=0.05)
        )
        url = str(stalled_server.make_url('/audio.mp3'))

        reply = await renderer.render_async(make_message(AudioContent(MediaUrl(url))))

        assert reply.text == f'🎵 {url}'


class TestRenderAudioLogs:
    TTS_TEXT = 'segredo do grupo'

    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.fixture
    async def tts_server(self):
        never = asyncio.Event()

        async def speak(request: web.Request) -> web.Response:
            return web.Response(body=b'fake-audio')

        async def refuse(request: web.Request) -> web.Response:
            return web.Response(status=HTTPStatus.FORBIDDEN)

        async def stall(request: web.Request) -> web.Response:
            await never.wait()
            return web.Response()

        async def loop(request: web.Request) -> web.Response:
            raise web.HTTPFound(request.rel_url)

        app = web.Application()
        app.router.add_get('/speak', speak)
        app.router.add_get('/refuse', refuse)
        app.router.add_get('/stall', stall)
        app.router.add_get('/loop', loop)
        async with TestServer(app) as server:
            yield server

    async def _render_logs(self, renderer, server, path: str) -> list[dict]:
        url = str(server.make_url(path).with_query(q=self.TTS_TEXT))
        with capture_logs() as logs:
            await renderer.render_async(make_message(AudioContent(MediaUrl(url))))
        return [log for log in logs if log['event'].startswith('discord_audio_')]

    @pytest.mark.anyio
    async def test_downloaded_logs_host_and_size_without_text(self, renderer, tts_server):
        logs = await self._render_logs(renderer, tts_server, '/speak')

        assert logs == [
            {
                'event': 'discord_audio_downloaded',
                'log_level': 'info',
                'host': tts_server.host,
                'size': len(b'fake-audio'),
            }
        ]

    @pytest.mark.anyio
    async def test_http_error_logs_host_and_status_without_text(self, renderer, tts_server):
        logs = await self._render_logs(renderer, tts_server, '/refuse')

        assert logs == [
            {
                'event': 'discord_audio_http_error',
                'log_level': 'warning',
                'host': tts_server.host,
                'status': HTTPStatus.FORBIDDEN,
            }
        ]

    @pytest.mark.anyio
    async def test_timeout_logs_host_and_error_type_without_text(
        self, renderer, tts_server, mocker
    ):
        mocker.patch.object(
            DiscordResponseRenderer, 'AUDIO_DOWNLOAD_TIMEOUT', aiohttp.ClientTimeout(total=0.05)
        )

        logs = await self._render_logs(renderer, tts_server, '/stall')

        assert logs == [
            {
                'event': 'discord_audio_download_failed',
                'log_level': 'warning',
                'host': tts_server.host,
                'error_type': 'TimeoutError',
            }
        ]

    @pytest.mark.anyio
    async def test_client_error_logs_type_not_its_message_with_the_url(self, renderer, tts_server):
        logs = await self._render_logs(renderer, tts_server, '/loop')

        assert logs == [
            {
                'event': 'discord_audio_download_failed',
                'log_level': 'warning',
                'host': tts_server.host,
                'error_type': 'TooManyRedirects',
            }
        ]

    @pytest.mark.anyio
    async def test_malformed_url_falls_back_to_the_link(self, renderer):
        url = 'http://[broken/preview.mp3'

        with capture_logs() as logs:
            reply = await renderer.render_async(make_message(AudioContent(MediaUrl(url))))

        assert reply.text == f'🎵 {url}'
        assert {'host': None, 'error_type': 'InvalidUrlClientError'}.items() <= logs[-1].items()
