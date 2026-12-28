from http import HTTPStatus
from pathlib import Path

import httpx
import pytest

from bot.data.media.whatsapp_media import WHATSAPP_VIDEO_MAX_BYTES
from bot.domain.commands.media.download import DownloadCommand
from bot.domain.exceptions import DownloadError
from bot.domain.models.command.config import Platform
from bot.domain.models.contents.message import Buffer, ImageContent, VideoContent
from bot.domain.models.media.download_target import DownloadTarget
from bot.domain.services.media.ytdlp_photo import YtDlpPhoto
from tests.factories.command_data import GroupCommandDataFactory
from tests.wiring import wired

DISCORD_GUILD_CAP = 25 * DownloadTarget.MIB


@pytest.fixture
def command():
    return wired(DownloadCommand)


class TestMatches:
    @pytest.mark.parametrize(
        ('text', 'expected'),
        [
            (',dl https://youtube.com/watch?v=abc', True),
            (', dl https://youtube.com/watch?v=abc', True),
            (', DL https://youtube.com/watch?v=abc', True),
            (', baixar https://instagram.com/reel/abc', True),
            (', dl http://example.com/video', True),
            (',dl', True),
            (',dl show', True),
            ('dl https://youtube.com', False),
            ('hello', False),
            (', dl no-url-here', False),
        ],
    )
    def test_matches(self, command, text, expected):
        assert command.parser.matches(text) is expected


class TestConfig:
    def test_runs_alone_to_bound_memory(self, command):
        assert command.config.exclusive is True


class TestRun:
    @pytest.mark.anyio
    async def test_returns_video_buffer(self, command, mock_ytdlp):
        data = GroupCommandDataFactory.build(text=',dl https://tiktok.com/@user/video/123')
        mock_ytdlp(
            calls=[
                (b'Test Video Title\n', b'', 0),
                (b'fake-video-data', b'', 0),
            ],
        )

        messages = await command.run(data)

        assert len(messages) == 1
        assert isinstance(messages[0].content, VideoContent)
        assert isinstance(messages[0].content.source, Buffer)
        assert messages[0].content.caption == 'Test Video Title'

    @pytest.mark.anyio
    async def test_status_sends_the_video_to_the_chat_and_the_group_status(
        self, command, mock_ytdlp
    ):
        data = GroupCommandDataFactory.build(text=',dl status https://tiktok.com/@user/video/123')
        mock_ytdlp(calls=[(b'Test Video Title\n', b'', 0), (b'fake-video-data', b'', 0)])

        chat, status = await command.run(data)

        assert (chat.group_status, status.group_status) == (False, True)
        assert status.content.source.data == chat.content.source.data == b'fake-video-data'

    @pytest.mark.anyio
    async def test_video_data_is_buffer(self, command, mock_ytdlp):
        data = GroupCommandDataFactory.build(text=',dl https://tiktok.com/@user/video/123')
        mock_ytdlp(
            calls=[
                (b'Title\n', b'', 0),
                (b'\x00\x01\x02video', b'', 0),
            ],
        )

        messages = await command.run(data)

        assert messages[0].content.source.data == b'\x00\x01\x02video'

    @pytest.mark.anyio
    async def test_extracts_url_from_text(self, command, mock_ytdlp):
        data = GroupCommandDataFactory.build(
            text=',dl check this https://tiktok.com/@user/video/123 nice'
        )
        mock_exec = mock_ytdlp(
            calls=[
                (b'TikTok\n', b'', 0),
                (b'data', b'', 0),
            ],
        )

        await command.run(data)

        first_call_args = mock_exec.call_args_list[0][0]
        assert 'https://tiktok.com/@user/video/123' in first_call_args

    @pytest.mark.anyio
    async def test_limits_to_single_playlist_item(self, command, mock_ytdlp):
        data = GroupCommandDataFactory.build(text=',dl https://x.com/i/status/123')
        mock_exec = mock_ytdlp(
            calls=[
                (b'Title\n', b'', 0),
                (b'video-data', b'', 0),
            ],
        )

        await command.run(data)

        for call in mock_exec.call_args_list:
            assert '--playlist-items' in call[0]
            assert '1' in call[0]

    @pytest.mark.anyio
    async def test_empty_title_defaults_to_video(self, command, mock_ytdlp):
        data = GroupCommandDataFactory.build(text=',dl https://example.com/v')
        mock_ytdlp(
            calls=[
                (b'\n', b'', 0),
                (b'data', b'', 0),
            ],
        )

        messages = await command.run(data)

        assert messages[0].content.caption == 'Vídeo'

    @pytest.mark.anyio
    async def test_failed_title_defaults_to_video(self, command, mock_ytdlp):
        data = GroupCommandDataFactory.build(text=',dl https://example.com/v')
        mock_ytdlp(calls=[(b'', b'ERROR: Unable to extract title', 1), (b'data', b'', 0)])

        messages = await command.run(data)

        assert messages[0].content.caption == 'Vídeo'

    @pytest.mark.anyio
    async def test_takes_the_cap_the_platform_set(self, tmp_path, mock_ytdlp):
        command = wired(DownloadCommand, spool=tmp_path)
        data = GroupCommandDataFactory.build(
            text=',dl https://x.com/i/status/123', reply_media_max_bytes=WHATSAPP_VIDEO_MAX_BYTES
        )
        mock_exec = mock_ytdlp(
            calls=[(b'Title\n', b'', 0), (b'video-data', b'', 0)],
        )

        await command.run(data)

        video_args = mock_exec.call_args_list[1][0]
        assert video_args[video_args.index('--max-filesize') + 1] == '100M'

    @pytest.mark.parametrize(
        ('platform', 'cap'),
        [(Platform.WHATSAPP, WHATSAPP_VIDEO_MAX_BYTES), (Platform.DISCORD, DISCORD_GUILD_CAP)],
    )
    @pytest.mark.anyio
    async def test_leaves_the_video_in_the_spool_unread(
        self, tmp_path, mock_ytdlp, mocker, platform, cap
    ):
        command = wired(DownloadCommand, spool=tmp_path)
        data = GroupCommandDataFactory.build(
            text=',dl https://x.com/i/status/123', platform=platform, reply_media_max_bytes=cap
        )
        mock_ytdlp(calls=[(b'Title\n', b'', 0), (b'video-data', b'', 0)])
        read = mocker.spy(Path, 'read_bytes')

        [message] = await command.run(data)

        read.assert_not_called()
        assert message.content.source.path.parent == tmp_path

    @pytest.mark.anyio
    async def test_keeps_the_inline_cap_when_the_platform_sets_none(self, tmp_path, mock_ytdlp):
        command = wired(DownloadCommand, spool=tmp_path)
        data = GroupCommandDataFactory.build(text=',dl https://x.com/i/status/123')
        mock_exec = mock_ytdlp(
            calls=[(b'Title\n', b'', 0), (b'video-data', b'', 0)],
        )

        await command.run(data)

        video_args = mock_exec.call_args_list[1][0]
        assert video_args[video_args.index('--max-filesize') + 1] == '16M'

    @pytest.mark.anyio
    async def test_prefers_the_best_format_under_the_size_cap(self, command, mock_ytdlp):
        data = GroupCommandDataFactory.build(text=',dl https://x.com/i/status/123')
        mock_exec = mock_ytdlp(
            calls=[(b'Title\n', b'', 0), (b'video-data', b'', 0)],
        )

        await command.run(data)

        video_args = mock_exec.call_args_list[1][0]
        assert video_args[video_args.index('-S') + 1] == 'size:16M'

    @pytest.mark.anyio
    async def test_empty_download_is_too_large(self, command, mock_ytdlp):
        # yt-dlp aborts an over-cap file with exit 0 and nothing on stdout.
        data = GroupCommandDataFactory.build(text=',dl https://x.com/i/status/123')
        stderr = b'[download] File is larger than max-filesize (72228985 bytes > 52428800 bytes).'
        mock_ytdlp(
            calls=[(b'Title\n', b'', 0), (b'', stderr, 0)],
        )

        with pytest.raises(DownloadError) as exc_info:
            await command.run(data)

        assert exc_info.value.user_message == 'Vídeo muito grande pra baixar 📦'

    @pytest.mark.anyio
    async def test_file_over_the_cap_is_too_large(self, command, mock_ytdlp, mocker):
        # A stream of unknown size slips past --max-filesize, so the file is checked too.
        data = GroupCommandDataFactory.build(text=',dl https://x.com/i/status/123')
        mock_ytdlp(
            calls=[(b'Title\n', b'', 0), (b'video-data', b'', 0)],
        )
        mocker.patch.object(DownloadTarget, 'INLINE_MAX_BYTES', len(b'video-data') - 1)

        with pytest.raises(DownloadError) as exc_info:
            await command.run(data)

        assert exc_info.value.user_message == 'Vídeo muito grande pra baixar 📦'


def _box(kind: bytes, payload: bytes) -> bytes:
    return (len(payload) + 8).to_bytes(4, 'big') + kind + payload


def _mp4(*handlers: bytes) -> bytes:
    tracks = b''.join(_box(b'hdlr', bytes(8) + handler + bytes(12)) for handler in handlers)
    return _box(b'ftyp', b'isom') + _box(b'moov', tracks) + _box(b'mdat', b'frames')


class TestSilentVideo:
    @pytest.mark.parametrize(
        ('video', 'gif_playback'),
        [
            (_mp4(b'vide'), True),
            (_mp4(b'vide', b'soun'), False),
            (b'not-an-mp4', False),
        ],
        ids=['silent', 'with-audio', 'not-mp4'],
    )
    @pytest.mark.anyio
    async def test_sends_silent_mp4_as_gif(self, command, mock_ytdlp, video, gif_playback):
        data = GroupCommandDataFactory.build(text=',dl https://x.com/a/status/1')
        mock_ytdlp(
            calls=[(b'Title\n', b'', 0), (video, b'', 0)],
        )

        messages = await command.run(data)

        assert messages[0].content.gif_playback is gif_playback


class TestByReference:
    @pytest.fixture
    def command(self, tmp_path):
        return wired(DownloadCommand, spool=tmp_path)

    def _data(
        self, text: str = ',dl https://x.com/a/status/1', cap: int = WHATSAPP_VIDEO_MAX_BYTES
    ):
        return GroupCommandDataFactory.build(text=text, reply_media_max_bytes=cap)

    @pytest.mark.parametrize(
        ('video', 'gif_playback'),
        [(_mp4(b'vide'), True), (_mp4(b'vide', b'soun'), False)],
        ids=['silent', 'with-audio'],
    )
    @pytest.mark.anyio
    async def test_checks_the_spooled_file_for_sound(
        self, command, mock_ytdlp, video, gif_playback
    ):
        mock_ytdlp(calls=[(b'Title\n', b'', 0), (video, b'', 0)])

        [message] = await command.run(self._data())

        assert message.content.gif_playback is gif_playback

    @pytest.mark.anyio
    async def test_show_sends_the_spooled_file_to_keep(self, command, mock_ytdlp):
        mock_ytdlp(calls=[(b'Title\n', b'', 0), (b'video-data', b'', 0)])

        [message] = await command.run(self._data(',dl show https://x.com/a/status/1'))

        assert message.content.view_once is False

    @pytest.mark.anyio
    async def test_spools_the_merged_youtube_mp4(self, command, youtube, tmp_path):
        [message] = await command.run(self._data(',dl https://youtu.be/abc'))

        assert (message.content.source.path.parent, message.content.source.path.suffix) == (
            tmp_path,
            '.mp4',
        )

    @pytest.mark.anyio
    async def test_removes_a_file_over_the_cap_from_the_spool(self, command, mock_ytdlp, tmp_path):
        mock_ytdlp(calls=[(b'Title\n', b'', 0), (b'video-data', b'', 0)])
        data = self._data(cap=len(b'video-data') - 1)

        with pytest.raises(DownloadError):
            await command.run(data)

        assert list(tmp_path.iterdir()) == []


class TestQuotedLink:
    @pytest.mark.anyio
    async def test_downloads_link_from_quoted_message(self, command, mock_ytdlp):
        data = GroupCommandDataFactory.build(
            text=',dl show', quoted_text=',dl https://instagram.com/reel/abc'
        )
        mock_exec = mock_ytdlp(
            calls=[
                (b'Reel\n', b'', 0),
                (b'video-data', b'', 0),
            ],
        )

        messages = await command.run(data)

        assert 'https://instagram.com/reel/abc' in mock_exec.call_args_list[0][0]
        assert messages[0].content.view_once is False

    @pytest.mark.anyio
    async def test_prefers_own_link_over_quoted(self, command, mock_ytdlp):
        data = GroupCommandDataFactory.build(
            text=',dl https://tiktok.com/@user/video/own',
            quoted_text=',dl https://instagram.com/reel/abc',
        )
        mock_exec = mock_ytdlp(
            calls=[
                (b'Title\n', b'', 0),
                (b'video-data', b'', 0),
            ],
        )

        await command.run(data)

        assert 'https://tiktok.com/@user/video/own' in mock_exec.call_args_list[0][0]

    @pytest.mark.anyio
    @pytest.mark.parametrize('quoted_text', [None, 'sem link aqui'])
    async def test_asks_for_link_when_none_found(self, command, quoted_text):
        data = GroupCommandDataFactory.build(text=',dl show', quoted_text=quoted_text)

        messages = await command.run(data)

        assert 'Cadê o link' in messages[0].content.text


class TestImagePost:
    IMAGE_URL = 'https://instagram.fvix7-1.fna.fbcdn.net/v/photo.jpg'

    @pytest.fixture
    def image_post(self, mock_ytdlp, respx_mock):
        def _factory(image_url: str = self.IMAGE_URL):
            image_route = respx_mock.get(image_url).mock(
                return_value=httpx.Response(HTTPStatus.OK, content=b'fake-image')
            )
            mock_exec = mock_ytdlp(
                calls=[
                    (b'\n', b'', 0),
                    (b'', b'ERROR: [Instagram] abc: There is no video in this post', 1),
                    (f'Post by someone\n{image_url}\n'.encode(), b'', 0),
                ],
            )
            return mock_exec, image_route

        return _factory

    @pytest.mark.anyio
    async def test_returns_image_buffer(self, command, image_post):
        data = GroupCommandDataFactory.build(text=',dl https://instagram.com/p/abc')
        image_post()

        messages = await command.run(data)

        assert isinstance(messages[0].content, ImageContent)
        assert isinstance(messages[0].content.source, Buffer)
        assert messages[0].content.source.data == b'fake-image'
        assert messages[0].content.caption == 'Post by someone'

    @pytest.mark.anyio
    async def test_reads_thumbnail_ignoring_missing_formats(self, command, image_post):
        data = GroupCommandDataFactory.build(text=',dl https://instagram.com/p/abc')
        mock_exec, _ = image_post()

        await command.run(data)

        image_call_args = mock_exec.call_args_list[2][0]
        assert '--ignore-no-formats-error' in image_call_args
        assert 'thumbnail' in image_call_args

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        'image_url',
        [
            'http://169.254.169.254/latest/meta-data',
            'http://instagram.fvix7-1.fna.fbcdn.net/v/photo.jpg',
            'https://fbcdn.net.evil.com/photo.jpg',
        ],
    )
    async def test_refuses_image_outside_instagram_cdn(self, command, image_post, image_url):
        data = GroupCommandDataFactory.build(text=',dl https://instagram.com/p/abc')
        _, image_route = image_post(image_url)

        with pytest.raises(DownloadError) as exc_info:
            await command.run(data)

        assert not image_route.called
        assert 'Não consegui baixar' in exc_info.value.user_message

    @pytest.mark.anyio
    async def test_image_extraction_error(self, command, mock_ytdlp):
        data = GroupCommandDataFactory.build(text=',dl https://instagram.com/p/abc')
        mock_ytdlp(
            calls=[
                (b'\n', b'', 0),
                (b'', b'ERROR: [Instagram] abc: There is no video in this post', 1),
                (b'', b'ERROR: [Instagram] abc: login required', 1),
            ],
        )

        with pytest.raises(DownloadError) as exc_info:
            await command.run(data)

        assert 'precisa de login' in exc_info.value.user_message

    @pytest.mark.anyio
    async def test_refuses_image_over_buffer_limit(self, command, image_post, mocker):
        data = GroupCommandDataFactory.build(text=',dl https://instagram.com/p/abc')
        image_post()
        mocker.patch.object(YtDlpPhoto, 'MAX_BUFFER', len(b'fake-image') - 1)

        with pytest.raises(DownloadError) as exc_info:
            await command.run(data)

        assert 'muito grande' in exc_info.value.user_message


class TestXPhotoPost:
    STATUS_ID = '2113164603517497460'
    API_URL = f'https://api.fxtwitter.com/status/{STATUS_ID}'
    PHOTO_URLS = (
        'https://pbs.twimg.com/media/first.jpg?name=orig',
        'https://pbs.twimg.com/media/second.jpg?name=orig',
    )
    NO_VIDEO = f'ERROR: [twitter] {STATUS_ID}: No video could be found in this tweet'

    @pytest.fixture
    def photo_tweet(self, mock_ytdlp, respx_mock):
        def _factory(photo_urls: tuple[str, ...] = self.PHOTO_URLS):
            mock_ytdlp(
                calls=[(b'\n', b'', 0), (b'', self.NO_VIDEO.encode(), 1)],
            )
            tweet = {
                'author': {'name': 'lucas'},
                'text': 'o vorcaro é doente',
                'media': {'photos': [{'url': url} for url in photo_urls]},
            }
            self.api_route = respx_mock.get(self.API_URL).mock(
                return_value=httpx.Response(HTTPStatus.OK, json={'code': 200, 'tweet': tweet})
            )
            return [
                respx_mock.get(url).mock(
                    return_value=httpx.Response(HTTPStatus.OK, content=f'photo-{index}'.encode())
                )
                for index, url in enumerate(photo_urls)
            ]

        return _factory

    def _data(self, url: str | None = None):
        url = url or f'https://x.com/mzradona/status/{self.STATUS_ID}'
        return GroupCommandDataFactory.build(text=f',dl show {url}')

    @pytest.mark.anyio
    async def test_sends_every_photo_in_order(self, command, photo_tweet):
        photo_tweet()

        messages = await command.run(self._data())

        assert [message.content.source.data for message in messages] == [b'photo-0', b'photo-1']
        assert all(isinstance(message.content.source, Buffer) for message in messages)

    @pytest.mark.anyio
    async def test_identifies_the_bot_to_the_photo_api(self, command, photo_tweet):
        # FxTwitter answers 403 to httpx's default python-httpx User-Agent.
        photo_tweet()

        await command.run(self._data())

        assert self.api_route.calls.last.request.headers['user-agent'].startswith('resenhazord2')

    @pytest.mark.anyio
    async def test_captions_only_the_first_photo(self, command, photo_tweet):
        photo_tweet()

        messages = await command.run(self._data())

        assert [message.content.caption for message in messages] == [
            'lucas - o vorcaro é doente',
            None,
        ]

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        'url',
        [
            f'https://twitter.com/mzradona/status/{STATUS_ID}?s=20',
            f'https://x.com/i/status/{STATUS_ID}',
            'https://t.co/AbC123xyz',
        ],
    )
    async def test_takes_the_status_id_from_yt_dlp_for_any_link(self, command, photo_tweet, url):
        photo_tweet()

        messages = await command.run(self._data(url))

        assert len(messages) == len(self.PHOTO_URLS)

    @pytest.mark.anyio
    async def test_refuses_photos_outside_the_x_cdn(self, command, photo_tweet):
        [route] = photo_tweet(('https://pbs.twimg.com.evil.com/media/first.jpg',))
        data = self._data()

        with pytest.raises(DownloadError) as exc_info:
            await command.run(data)

        assert exc_info.value.user_message == 'Esse tweet não tem vídeo 📸'
        assert not route.called

    @pytest.mark.anyio
    async def test_tweet_without_photos_keeps_the_no_video_reply(self, command, photo_tweet):
        photo_tweet(())
        data = self._data()

        with pytest.raises(DownloadError) as exc_info:
            await command.run(data)

        assert exc_info.value.user_message == 'Esse tweet não tem vídeo 📸'

    @pytest.mark.anyio
    async def test_error_without_a_status_id_keeps_the_no_video_reply(self, command, mock_ytdlp):
        mock_ytdlp(
            calls=[(b'\n', b'', 0), (b'', b'ERROR: No video could be found in this tweet', 1)],
        )
        data = self._data()

        with pytest.raises(DownloadError) as exc_info:
            await command.run(data)

        assert exc_info.value.user_message == 'Esse tweet não tem vídeo 📸'

    @pytest.mark.anyio
    async def test_unreachable_photo_api_keeps_the_no_video_reply(
        self, command, mock_ytdlp, respx_mock
    ):
        mock_ytdlp(
            calls=[(b'\n', b'', 0), (b'', self.NO_VIDEO.encode(), 1)],
        )
        # 500, not 503: HttpClient retries 502-504 with backoff, which would only slow this down.
        respx_mock.get(self.API_URL).mock(
            return_value=httpx.Response(HTTPStatus.INTERNAL_SERVER_ERROR)
        )
        data = self._data()

        with pytest.raises(DownloadError) as exc_info:
            await command.run(data)

        assert exc_info.value.user_message == 'Esse tweet não tem vídeo 📸'

    @pytest.mark.anyio
    async def test_photo_api_answering_html_keeps_the_no_video_reply(
        self, command, mock_ytdlp, respx_mock
    ):
        mock_ytdlp(
            calls=[(b'\n', b'', 0), (b'', self.NO_VIDEO.encode(), 1)],
        )
        respx_mock.get(self.API_URL).mock(
            return_value=httpx.Response(HTTPStatus.OK, text='<html>blocked</html>')
        )
        data = self._data()

        with pytest.raises(DownloadError) as exc_info:
            await command.run(data)

        assert exc_info.value.user_message == 'Esse tweet não tem vídeo 📸'

    @pytest.mark.anyio
    async def test_refuses_a_photo_over_the_buffer_limit(self, command, photo_tweet, mocker):
        photo_tweet()
        mocker.patch.object(YtDlpPhoto, 'MAX_BUFFER', len(b'photo-0') - 1)
        data = self._data()

        with pytest.raises(DownloadError) as exc_info:
            await command.run(data)

        assert exc_info.value.user_message == 'Vídeo muito grande pra baixar 📦'


class FakeYouTube:
    # YouTube serves video and audio apart: a single format fails, a merge writes a file.
    NO_SINGLE_FORMAT = b'ERROR: [youtube] abc: Requested format is not available.'

    def __init__(self, mocker) -> None:
        self._mocker = mocker
        self.video = _mp4(b'vide', b'soun')
        self.exec = mocker.patch(
            'bot.infrastructure.outside.child_process.asyncio.create_subprocess_exec',
            side_effect=self._run,
        )

    def download_args(self) -> tuple:
        return self.exec.call_args_list[-1][0]

    def _run(self, *args, **_kwargs):
        stdout, stderr, returncode = self._answer(args)
        process = self._mocker.AsyncMock(returncode=returncode)
        process.communicate.return_value = (stdout, stderr)
        return process

    def _answer(self, args: tuple) -> tuple[bytes, bytes, int]:
        # --print alone only simulates; --no-simulate prints and downloads.
        if '--print' in args and '--no-simulate' not in args:
            return b'Gato caindo\n', b'', 0
        if '--merge-output-format' not in args:
            return b'', self.NO_SINGLE_FORMAT, 1
        template = args[args.index('-o') + 1]
        Path(template.replace('%(ext)s', 'mp4')).write_bytes(self.video)
        return b'', b'', 0


@pytest.fixture
def youtube(mocker):
    return FakeYouTube(mocker)


class TestYouTube:
    MERGED_FORMAT = 'bv*[vcodec^=avc1]+ba[ext=m4a]/b[ext=mp4]'

    @pytest.mark.parametrize(
        'url',
        [
            'https://www.youtube.com/watch?v=abc',
            'https://youtube.com/watch?v=abc',
            'https://m.youtube.com/watch?v=abc',
            'https://www.youtube.com/shorts/abc',
            'https://youtu.be/abc',
            'https://music.youtube.com/watch?v=abc',
        ],
    )
    @pytest.mark.anyio
    async def test_sends_the_merged_mp4_with_the_title(self, command, youtube, url):
        data = GroupCommandDataFactory.build(text=f',dl {url}')

        messages = await command.run(data)

        assert messages[0].content.source.data == youtube.video
        assert messages[0].content.caption == 'Gato caindo'

    @pytest.mark.anyio
    async def test_merges_h264_and_aac_into_an_mp4_under_the_cap(self, command, youtube):
        data = GroupCommandDataFactory.build(text=',dl https://youtu.be/abc')

        await command.run(data)

        download_args = youtube.download_args()
        assert download_args[download_args.index('-f') + 1] == self.MERGED_FORMAT
        assert download_args[download_args.index('--merge-output-format') + 1] == 'mp4'
        assert download_args[download_args.index('--max-filesize') + 1] == '16M'

    @pytest.mark.anyio
    async def test_passes_cookies_to_the_merge(self, youtube):
        command = wired(DownloadCommand, cookies_path='/secrets/cookies.txt')
        data = GroupCommandDataFactory.build(text=',dl https://youtu.be/abc')

        await command.run(data)

        download_args = youtube.download_args()
        assert download_args[download_args.index('--cookies') + 1] == '/secrets/cookies.txt'

    @pytest.mark.anyio
    async def test_solves_the_player_challenge_with_node(self, command, youtube):
        data = GroupCommandDataFactory.build(text=',dl https://youtu.be/abc')

        await command.run(data)

        download_args = youtube.download_args()
        assert download_args[download_args.index('--js-runtimes') + 1] == 'node'

    @pytest.mark.anyio
    async def test_lookalike_host_keeps_the_stream(self, command, youtube):
        data = GroupCommandDataFactory.build(text=',dl https://notyoutube.com/watch?v=abc')

        with pytest.raises(DownloadError) as exc_info:
            await command.run(data)

        assert 'Requested format is not available' in str(exc_info.value)


class TestCookies:
    @pytest.mark.anyio
    async def test_passes_cookies_to_both_subprocesses(self, mock_ytdlp):
        command = wired(DownloadCommand, cookies_path='/secrets/cookies.txt')
        data = GroupCommandDataFactory.build(text=',dl https://instagram.com/reel/abc')
        mock_exec = mock_ytdlp(
            calls=[
                (b'Reel\n', b'', 0),
                (b'video-data', b'', 0),
            ],
        )

        await command.run(data)

        for call in mock_exec.call_args_list:
            assert '--cookies' in call[0]
            assert '/secrets/cookies.txt' in call[0]

    @pytest.mark.anyio
    async def test_omits_cookies_when_unset(self, command, mock_ytdlp):
        data = GroupCommandDataFactory.build(text=',dl https://instagram.com/reel/abc')
        mock_exec = mock_ytdlp(
            calls=[
                (b'Title\n', b'', 0),
                (b'data', b'', 0),
            ],
        )

        await command.run(data)

        for call in mock_exec.call_args_list:
            assert '--cookies' not in call[0]


class TestErrors:
    @pytest.mark.anyio
    async def test_generic_ytdlp_error(self, command, mock_ytdlp):
        data = GroupCommandDataFactory.build(text=',dl https://youtube.com/watch?v=abc')
        mock_ytdlp(
            calls=[
                (b'Title\n', b'', 0),
                (b'', b'ERROR: not found', 1),
            ],
        )

        with pytest.raises(DownloadError) as exc_info:
            await command.run(data)

        assert 'Não consegui baixar' in exc_info.value.user_message

    @pytest.mark.anyio
    async def test_private_video(self, command, mock_ytdlp):
        data = GroupCommandDataFactory.build(text=',dl https://youtube.com/watch?v=abc')
        mock_ytdlp(
            calls=[
                (b'Title\n', b'', 0),
                (b'', b'ERROR: Private video', 1),
            ],
        )

        with pytest.raises(DownloadError) as exc_info:
            await command.run(data)

        assert 'privado' in exc_info.value.user_message

    @pytest.mark.anyio
    async def test_video_unavailable(self, command, mock_ytdlp):
        data = GroupCommandDataFactory.build(text=',dl https://youtube.com/watch?v=abc')
        mock_ytdlp(
            calls=[
                (b'Title\n', b'', 0),
                (b'', b'ERROR: Video unavailable', 1),
            ],
        )

        with pytest.raises(DownloadError) as exc_info:
            await command.run(data)

        assert 'não está disponível' in exc_info.value.user_message

    @pytest.mark.anyio
    async def test_age_restricted(self, command, mock_ytdlp):
        data = GroupCommandDataFactory.build(text=',dl https://youtube.com/watch?v=abc')
        mock_ytdlp(
            calls=[
                (b'Title\n', b'', 0),
                (b'', b'ERROR: Sign in to confirm your age', 1),
            ],
        )

        with pytest.raises(DownloadError) as exc_info:
            await command.run(data)

        assert 'restrição de idade' in exc_info.value.user_message

    @pytest.mark.anyio
    async def test_forbidden(self, command, mock_ytdlp):
        data = GroupCommandDataFactory.build(text=',dl https://youtube.com/watch?v=abc')
        mock_ytdlp(
            calls=[
                (b'Title\n', b'', 0),
                (b'', b'HTTP Error 403: Forbidden', 1),
            ],
        )

        with pytest.raises(DownloadError) as exc_info:
            await command.run(data)

        assert 'bloqueado' in exc_info.value.user_message

    @pytest.mark.anyio
    async def test_unsupported_url(self, command, mock_ytdlp):
        data = GroupCommandDataFactory.build(text=',dl https://example.com/unknown')
        mock_ytdlp(
            calls=[
                (b'Title\n', b'', 0),
                (b'', b'ERROR: Unsupported URL: https://example.com/unknown', 1),
            ],
        )

        with pytest.raises(DownloadError) as exc_info:
            await command.run(data)

        assert 'não é suportado' in exc_info.value.user_message

    @pytest.mark.anyio
    async def test_login_required(self, command, mock_ytdlp):
        data = GroupCommandDataFactory.build(text=',dl https://instagram.com/reel/abc')
        mock_ytdlp(
            calls=[
                (b'Title\n', b'', 0),
                (
                    b'',
                    b'ERROR: [Instagram] abc: login required',
                    1,
                ),
            ],
        )

        with pytest.raises(DownloadError) as exc_info:
            await command.run(data)

        assert 'precisa de login' in exc_info.value.user_message

    @pytest.mark.anyio
    async def test_subprocess_exception(self, command, mocker):
        data = GroupCommandDataFactory.build(text=',dl https://youtube.com/watch?v=abc')
        mocker.patch(
            'bot.infrastructure.outside.child_process.asyncio.create_subprocess_exec',
            side_effect=FileNotFoundError('yt-dlp not found'),
        )

        with pytest.raises(DownloadError) as exc_info:
            await command.run(data)

        assert 'Não consegui baixar' in exc_info.value.user_message
