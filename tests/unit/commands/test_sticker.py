from http import HTTPStatus
from pathlib import Path

import httpx
import pytest

from bot.domain.commands.media.sticker import StickerCommand
from bot.domain.exceptions import DownloadError, StickerAudioError
from bot.domain.models.media.download_target import DownloadTarget
from bot.domain.services.sticker.sticker_audio import StickerAudio
from bot.domain.services.sticker.sticker_creator import StickerCreator
from tests.factories.command_data import GroupCommandDataFactory
from tests.wiring import wired

MESSAGE_ID = 'MSG_42'
LINK = 'https://x.com/fulano/status/123'


@pytest.fixture
def command(mock_whatsapp):
    cmd = wired(StickerCommand)
    cmd._whatsapp = mock_whatsapp
    return cmd


class TestMatches:
    @pytest.mark.parametrize(
        ('text', 'expected'),
        [
            (',stic', True),
            (', stic', True),
            (', STIC', True),
            (', stic crop', True),
            (', stic full', True),
            (', stic circle', True),
            (', stic rounded', True),
            (', sticker', True),
            (', fig', True),
            (', figurinha', True),
            (', stic Anime | Sandro', True),
            (', stic mute', True),
            (', stic crop Anime | Sandro', True),
            (', sticker Meu Pack', True),
            (', stic -50%', True),
            (', stic -1%', True),
            (', stic -99%', True),
            (', stic crop -25%', True),
            (', stic -50% Anime | Sandro', True),
            (', stic 93', True),
            (', stic quality 93', True),
            (', stic crop 50', True),
            (', stic https://www.instagram.com/reel/abc/', True),
            (', stic circle https://x.com/fulano/status/123', True),
            (', stic mute https://youtube.com/shorts/abc | Pack | Autor', True),
            (', stic 7s https://x.com/fulano/status/123', True),
            (', stic circle 3s mute https://x.com/fulano/status/123 | Pack | Autor', True),
            ('stic', False),
            ('hello', False),
        ],
    )
    def test_matches(self, command, text, expected):
        assert command.parser.matches(text) is expected


class TestNoMedia:
    @pytest.mark.anyio
    async def test_no_media_returns_error(self, command):
        data = GroupCommandDataFactory.build(text=',stic')

        messages = await command.run(data)

        assert len(messages) == 1
        assert 'imagem' in messages[0].content.text
        assert 'gif' in messages[0].content.text
        assert 'link' in messages[0].content.text

    @pytest.mark.anyio
    async def test_audio_media_returns_error(self, command):
        data = GroupCommandDataFactory.build(
            text=',stic',
            media_type='audio',
            media_source='direct',
        )

        messages = await command.run(data)

        assert len(messages) == 1
        assert 'imagem' in messages[0].content.text


class TestStickerCreation:
    @pytest.mark.anyio
    async def test_creates_sticker_from_direct_image(self, command, mock_whatsapp, mocker):
        mock_whatsapp.download_media.return_value = b'image-data'
        data = GroupCommandDataFactory.build(
            text=',stic',
            media_type='image',
            media_source='direct',
            message_id=MESSAGE_ID,
        )
        mock_create = mocker.patch(
            'bot.domain.commands.media.sticker.StickerCreator.create',
            return_value=b'sticker-data',
        )

        messages = await command.run(data)

        assert len(messages) == 1
        assert messages[0].content.data == b'sticker-data'
        mock_whatsapp.download_media.assert_called_once_with(MESSAGE_ID, 'direct')
        mock_create.assert_called_once_with(b'image-data', 'full', 0, 10)

    @pytest.mark.anyio
    async def test_creates_sticker_from_quoted_sticker(self, command, mock_whatsapp, mocker):
        mock_whatsapp.download_media.return_value = b'sticker-data'
        data = GroupCommandDataFactory.build(
            text=',stic',
            media_type='sticker',
            media_source='quoted',
            message_id=MESSAGE_ID,
        )
        mock_create = mocker.patch(
            'bot.domain.commands.media.sticker.StickerCreator.create',
            return_value=b'new-sticker',
        )

        messages = await command.run(data)

        assert len(messages) == 1
        assert messages[0].content.data == b'new-sticker'
        mock_whatsapp.download_media.assert_called_once_with(MESSAGE_ID, 'quoted')
        mock_create.assert_called_once_with(b'sticker-data', 'full', 0, 10)

    @pytest.mark.anyio
    async def test_creates_sticker_from_quoted_video(self, command, mock_whatsapp, mocker):
        mock_whatsapp.download_media.return_value = b'video-data'
        data = GroupCommandDataFactory.build(
            text=',stic',
            media_type='video',
            media_source='quoted',
            message_id=MESSAGE_ID,
        )
        mock_create = mocker.patch(
            'bot.domain.commands.media.sticker.StickerCreator.create',
            return_value=b'sticker-data',
        )

        await command.run(data)

        mock_whatsapp.download_media.assert_called_once_with(MESSAGE_ID, 'quoted')
        mock_create.assert_called_once_with(b'video-data', 'full', 0, 10)

    @pytest.mark.anyio
    async def test_sticker_type_option(self, command, mock_whatsapp, mocker):
        mock_whatsapp.download_media.return_value = b'image-data'
        data = GroupCommandDataFactory.build(
            text=',stic crop',
            media_type='image',
            media_source='direct',
            message_id=MESSAGE_ID,
        )
        mock_create = mocker.patch(
            'bot.domain.commands.media.sticker.StickerCreator.create',
            return_value=b'sticker-data',
        )

        await command.run(data)

        mock_create.assert_called_once_with(b'image-data', 'crop', 0, 10)

    @pytest.mark.anyio
    @pytest.mark.parametrize('sticker_type', ['crop', 'full', 'circle', 'rounded'])
    async def test_all_sticker_types(self, command, mock_whatsapp, mocker, sticker_type):
        mock_whatsapp.download_media.return_value = b'data'
        data = GroupCommandDataFactory.build(
            text=f',stic {sticker_type}',
            media_type='image',
            media_source='direct',
            message_id=MESSAGE_ID,
        )
        mock_create = mocker.patch(
            'bot.domain.commands.media.sticker.StickerCreator.create',
            return_value=b'sticker',
        )

        await command.run(data)

        mock_create.assert_called_once_with(b'data', sticker_type, 0, 10)

    @pytest.mark.anyio
    async def test_returns_sticker_content(self, command, mock_whatsapp, mocker):
        mock_whatsapp.download_media.return_value = b'img'
        data = GroupCommandDataFactory.build(
            text=',stic',
            media_type='image',
            media_source='direct',
            message_id=MESSAGE_ID,
        )
        mocker.patch(
            'bot.domain.commands.media.sticker.StickerCreator.create',
            return_value=b'webp-sticker',
        )

        messages = await command.run(data)

        assert messages[0].content.type == 'sticker'
        assert messages[0].content.data == b'webp-sticker'
        assert messages[0].content.pack == 'Resenha'
        assert messages[0].content.author == 'resenhazord.smarzaro.dev'

    @pytest.mark.anyio
    async def test_uses_proactive_media_buffer(self, command, mock_whatsapp, mocker):
        data = GroupCommandDataFactory.build(
            text=',stic',
            media_type='image',
            media_source='direct',
            message_id=MESSAGE_ID,
            media_buffer=b'proactive-image',
        )
        mock_create = mocker.patch(
            'bot.domain.commands.media.sticker.StickerCreator.create',
            return_value=b'sticker-data',
        )

        messages = await command.run(data)

        assert len(messages) == 1
        mock_whatsapp.download_media.assert_not_called()
        mock_create.assert_called_once_with(b'proactive-image', 'full', 0, 10)


class TestPackAuthor:
    @pytest.mark.anyio
    async def test_custom_pack_and_author(self, command, mock_whatsapp, mocker):
        mock_whatsapp.download_media.return_value = b'img'
        data = GroupCommandDataFactory.build(
            text=',stic Anime | Sandro',
            media_type='image',
            media_source='direct',
            message_id=MESSAGE_ID,
        )
        mocker.patch(
            'bot.domain.commands.media.sticker.StickerCreator.create',
            return_value=b'sticker',
        )

        messages = await command.run(data)

        assert messages[0].content.pack == 'Anime'
        assert messages[0].content.author == 'Sandro'

    @pytest.mark.anyio
    async def test_custom_pack_only(self, command, mock_whatsapp, mocker):
        mock_whatsapp.download_media.return_value = b'img'
        data = GroupCommandDataFactory.build(
            text=',stic Meu Pack',
            media_type='image',
            media_source='direct',
            message_id=MESSAGE_ID,
        )
        mocker.patch(
            'bot.domain.commands.media.sticker.StickerCreator.create',
            return_value=b'sticker',
        )

        messages = await command.run(data)

        assert messages[0].content.pack == 'Meu Pack'
        assert messages[0].content.author == 'resenhazord.smarzaro.dev'

    @pytest.mark.anyio
    async def test_custom_pack_with_type(self, command, mock_whatsapp, mocker):
        mock_whatsapp.download_media.return_value = b'img'
        data = GroupCommandDataFactory.build(
            text=',stic crop Anime | Sandro',
            media_type='image',
            media_source='direct',
            message_id=MESSAGE_ID,
        )
        mocker.patch(
            'bot.domain.commands.media.sticker.StickerCreator.create',
            return_value=b'sticker',
        )

        messages = await command.run(data)

        assert messages[0].content.pack == 'Anime'
        assert messages[0].content.author == 'Sandro'


class TestQualityReduction:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('text', 'expected'),
        [
            (',stic -1%', 1),
            (',stic -50%', 50),
            (',stic -99%', 99),
            (',stic crop -25%', 25),
        ],
    )
    async def test_quality_reduction_forwarded(
        self, command, mock_whatsapp, mocker, text, expected
    ):
        mock_whatsapp.download_media.return_value = b'img'
        data = GroupCommandDataFactory.build(
            text=text,
            media_type='image',
            media_source='direct',
            message_id=MESSAGE_ID,
        )
        mock_create = mocker.patch(
            'bot.domain.commands.media.sticker.StickerCreator.create',
            return_value=b'sticker',
        )

        await command.run(data)

        assert mock_create.call_args.args[2] == expected

    @pytest.mark.anyio
    async def test_quality_coexists_with_pack_author(self, command, mock_whatsapp, mocker):
        mock_whatsapp.download_media.return_value = b'img'
        data = GroupCommandDataFactory.build(
            text=',stic -30% Anime | Sandro',
            media_type='image',
            media_source='direct',
            message_id=MESSAGE_ID,
        )
        mock_create = mocker.patch(
            'bot.domain.commands.media.sticker.StickerCreator.create',
            return_value=b'sticker',
        )

        messages = await command.run(data)

        mock_create.assert_called_once_with(b'img', 'full', 30, 10)
        assert messages[0].content.pack == 'Anime'
        assert messages[0].content.author == 'Sandro'

    def test_parse_quality_none(self, command):
        assert command._parse_quality_reduction(None) == 0

    def test_parse_quality_token(self, command):
        assert command._parse_quality_reduction('-42%') == 42

    @pytest.mark.parametrize(
        ('token', 'expected'),
        [
            ('93%', 93),
            ('93', 93),
            ('50%', 50),
            ('50', 50),
            ('-25%', 25),
            ('-25', 25),
        ],
    )
    def test_parse_quality_with_and_without_percent(self, command, token, expected):
        assert command._parse_quality_reduction(token) == expected


class TestAudio:
    VIDEO = b'\x00\x00\x00\x18ftypmp42' + bytes(16)

    @pytest.fixture(autouse=True)
    def create(self, mocker):
        return mocker.patch.object(StickerCreator, 'create', return_value=b'webp')

    @pytest.fixture
    def from_video(self, mocker):
        return mocker.patch.object(StickerAudio, 'from_video', return_value=b'opus')

    def _data(self, text: str = ',stic', **media):
        defaults = {'media_type': 'video', 'media_source': 'quoted', 'media_buffer': self.VIDEO}
        return GroupCommandDataFactory.build(text=text, **{**defaults, **media})

    @pytest.mark.anyio
    async def test_a_video_sticker_keeps_the_soundtrack(self, command, from_video):
        messages = await command.run(self._data())

        from_video.assert_awaited_once_with(self.VIDEO, 10)
        assert messages[0].content.audio == b'opus'

    @pytest.mark.anyio
    async def test_mute_drops_the_soundtrack(self, command, from_video):
        messages = await command.run(self._data(',stic mute'))

        from_video.assert_not_awaited()
        assert messages[0].content.audio is None

    @pytest.mark.anyio
    async def test_a_quoted_audio_sticker_keeps_its_audio(self, command, from_video):
        data = self._data(media_type='sticker', media_buffer=b'RIFF-webp', media_audio=b'ogg')

        messages = await command.run(data)

        from_video.assert_not_awaited()
        assert messages[0].content.audio == b'ogg'

    @pytest.mark.anyio
    async def test_mute_drops_a_quoted_sticker_audio(self, command, from_video):
        data = self._data(',stic mute', media_type='sticker', media_audio=b'ogg')

        messages = await command.run(data)

        assert messages[0].content.audio is None

    @pytest.mark.anyio
    async def test_an_image_sticker_has_no_audio(self, command, from_video):
        data = self._data(media_type='image', media_buffer=b'\x89PNG')

        messages = await command.run(data)

        from_video.assert_not_awaited()
        assert messages[0].content.audio is None

    @pytest.mark.anyio
    async def test_sends_the_sticker_silent_when_the_audio_fails(self, command, mocker):
        mocker.patch.object(StickerAudio, 'from_video', side_effect=StickerAudioError('boom'))

        messages = await command.run(self._data())

        assert (messages[0].content.data, messages[0].content.audio) == (b'webp', None)

    @pytest.mark.anyio
    async def test_mute_leaves_pack_and_author_alone(self, command, from_video):
        messages = await command.run(self._data(',stic mute Anime | Sandro'))

        assert (messages[0].content.pack, messages[0].content.author) == ('Anime', 'Sandro')


class TestParsePackAuthor:
    def test_empty_args(self, command):
        assert command._parse_pack_author('') == ('', '')

    def test_pack_only(self, command):
        assert command._parse_pack_author('Anime') == ('Anime', '')

    def test_pack_and_author(self, command):
        assert command._parse_pack_author('Anime | Sandro') == ('Anime', 'Sandro')

    def test_pipe_with_spaces(self, command):
        assert command._parse_pack_author('My Pack | My Author') == ('My Pack', 'My Author')

    def test_pipe_without_spaces(self, command):
        assert command._parse_pack_author('Pack|Author') == ('Pack', 'Author')


class FakeYtDlp:
    # A clip cuts through ffmpeg into the mp4 file the output template names.
    CLIP = b'\x00\x00\x00\x18ftypmp42' + bytes(16)

    def __init__(self, mocker) -> None:
        self._mocker = mocker
        self.clip = (self.CLIP, b'', 0)
        self.thumbnail = (b'', b'', 1)
        self.exec = mocker.patch(
            'bot.infrastructure.outside.child_process.asyncio.create_subprocess_exec',
            side_effect=self._run,
        )

    def clip_args(self) -> tuple:
        return self.exec.call_args_list[0][0]

    def _run(self, *args, **_kwargs):
        stdout, stderr, returncode = self.thumbnail if 'thumbnail' in args else self._cut(args)
        process = self._mocker.AsyncMock(returncode=returncode)
        process.communicate.return_value = (stdout, stderr)
        return process

    def _cut(self, args: tuple) -> tuple[bytes, bytes, int]:
        video, stderr, returncode = self.clip
        if video:
            template = args[args.index('-o') + 1]
            Path(template.replace('%(ext)s', 'mp4')).write_bytes(video)
        return b'Clipe \xc2\xb7 Canal\n', stderr, returncode


class TestLink:
    PHOTO_URL = 'https://instagram.fvix7-1.fna.fbcdn.net/v/photo.jpg'
    NO_VIDEO_IN_POST = b'ERROR: [Instagram] abc: There is no video in this post'

    @pytest.fixture
    def yt_dlp(self, mocker):
        return FakeYtDlp(mocker)

    @pytest.fixture(autouse=True)
    def create(self, mocker):
        return mocker.patch.object(StickerCreator, 'create', return_value=b'webp')

    @pytest.fixture(autouse=True)
    def from_video(self, mocker):
        return mocker.patch.object(StickerAudio, 'from_video', return_value=b'opus')

    @pytest.mark.anyio
    async def test_makes_the_sticker_from_the_link_video(self, command, yt_dlp, create):
        messages = await command.run(GroupCommandDataFactory.build(text=f',stic {LINK}'))

        create.assert_awaited_once_with(FakeYtDlp.CLIP, 'full', 0, 10)
        assert messages[0].content.data == b'webp'

    @pytest.mark.anyio
    async def test_downloads_only_the_first_seconds(self, command, yt_dlp):
        await command.run(GroupCommandDataFactory.build(text=f',stic {LINK}'))

        args = yt_dlp.clip_args()
        assert args[args.index('--download-sections') + 1] == '*0-10'

    @pytest.mark.anyio
    async def test_keeps_the_download_size_cap(self, command, yt_dlp):
        await command.run(GroupCommandDataFactory.build(text=f',stic {LINK}'))

        args = yt_dlp.clip_args()
        assert args[args.index('--max-filesize') + 1] == '16M'

    @pytest.mark.anyio
    async def test_caps_the_cut_while_it_downloads(self, command, yt_dlp):
        # yt-dlp skips --max-filesize for a cut: ffmpeg downloads it and stops at -fs.
        await command.run(GroupCommandDataFactory.build(text=f',stic {LINK}'))

        args = yt_dlp.clip_args()
        expected = f'ffmpeg:-fs {DownloadTarget.INLINE_MAX_BYTES}'
        assert args[args.index('--downloader-args') + 1] == expected

    @pytest.mark.anyio
    async def test_a_clip_over_the_cap_is_too_large(self, command, yt_dlp, create, mocker):
        mocker.patch.object(DownloadTarget, 'INLINE_MAX_BYTES', len(FakeYtDlp.CLIP) - 1)
        data = GroupCommandDataFactory.build(text=f',stic {LINK}')

        with pytest.raises(DownloadError) as exc_info:
            await command.run(data)

        assert exc_info.value.user_message == 'Vídeo muito grande pra baixar 📦'
        create.assert_not_awaited()

    @pytest.mark.anyio
    async def test_takes_the_link_from_the_quoted_message(self, command, yt_dlp):
        data = GroupCommandDataFactory.build(text=',stic', quoted_text=f'olha isso {LINK}')

        await command.run(data)

        assert LINK in yt_dlp.clip_args()

    @pytest.mark.anyio
    async def test_passes_the_cookies(self, yt_dlp):
        command = wired(StickerCommand, cookies_path='/secrets/cookies.txt')

        await command.run(GroupCommandDataFactory.build(text=f',stic {LINK}'))

        args = yt_dlp.clip_args()
        assert args[args.index('--cookies') + 1] == '/secrets/cookies.txt'

    @pytest.mark.anyio
    async def test_attached_media_wins_over_the_link(self, command, yt_dlp, create):
        data = GroupCommandDataFactory.build(
            text=f',stic {LINK}', media_type='image', media_buffer=b'own-image'
        )

        await command.run(data)

        yt_dlp.exec.assert_not_called()
        create.assert_awaited_once_with(b'own-image', 'full', 0, 10)

    @pytest.mark.anyio
    async def test_applies_the_sticker_type(self, command, yt_dlp, create):
        await command.run(GroupCommandDataFactory.build(text=f',stic circle {LINK}'))

        create.assert_awaited_once_with(FakeYtDlp.CLIP, 'circle', 0, 10)

    @pytest.mark.anyio
    async def test_the_link_is_not_the_pack_name(self, command, yt_dlp):
        messages = await command.run(GroupCommandDataFactory.build(text=f',stic {LINK}'))

        assert (messages[0].content.pack, messages[0].content.author) == (
            StickerCreator.DEFAULT_PACK,
            StickerCreator.DEFAULT_AUTHOR,
        )

    @pytest.mark.anyio
    async def test_reads_pack_and_author_after_the_link(self, command, yt_dlp):
        data = GroupCommandDataFactory.build(text=f',stic mute {LINK} | Pack | Autor')

        messages = await command.run(data)

        assert (messages[0].content.pack, messages[0].content.author) == ('Pack', 'Autor')

    @pytest.mark.anyio
    async def test_keeps_the_soundtrack(self, command, yt_dlp, from_video):
        messages = await command.run(GroupCommandDataFactory.build(text=f',stic {LINK}'))

        from_video.assert_awaited_once_with(FakeYtDlp.CLIP, 10)
        assert messages[0].content.audio == b'opus'

    @pytest.mark.anyio
    async def test_mute_drops_the_soundtrack(self, command, yt_dlp, from_video):
        messages = await command.run(GroupCommandDataFactory.build(text=f',stic mute {LINK}'))

        from_video.assert_not_awaited()
        assert messages[0].content.audio is None

    @pytest.mark.anyio
    async def test_a_failed_download_gets_the_dl_error(self, command, yt_dlp, create):
        yt_dlp.clip = (b'', b'ERROR: [twitter] 123: Private video', 1)
        data = GroupCommandDataFactory.build(text=f',stic {LINK}')

        with pytest.raises(DownloadError) as exc_info:
            await command.run(data)

        assert exc_info.value.user_message == 'Esse vídeo é privado 🔒'
        create.assert_not_awaited()

    @pytest.mark.anyio
    async def test_a_photo_post_becomes_a_sticker(self, command, yt_dlp, create, respx_mock):
        yt_dlp.clip = (b'', self.NO_VIDEO_IN_POST, 1)
        yt_dlp.thumbnail = (f'Post\n{self.PHOTO_URL}\n'.encode(), b'', 0)
        respx_mock.get(self.PHOTO_URL).mock(
            return_value=httpx.Response(HTTPStatus.OK, content=b'photo')
        )
        data = GroupCommandDataFactory.build(text=',stic https://www.instagram.com/p/abc/')

        await command.run(data)

        create.assert_awaited_once_with(b'photo', 'full', 0, 10)


class TestDuration:
    VIDEO = TestAudio.VIDEO

    @pytest.fixture
    def yt_dlp(self, mocker):
        return FakeYtDlp(mocker)

    @pytest.fixture(autouse=True)
    def create(self, mocker):
        return mocker.patch.object(StickerCreator, 'create', return_value=b'webp')

    @pytest.fixture(autouse=True)
    def from_video(self, mocker):
        return mocker.patch.object(StickerAudio, 'from_video', return_value=b'opus')

    @pytest.mark.anyio
    async def test_downloads_only_the_asked_seconds(self, command, yt_dlp):
        await command.run(GroupCommandDataFactory.build(text=f',stic 7s {LINK}'))

        args = yt_dlp.clip_args()
        assert args[args.index('--download-sections') + 1] == '*0-7'

    @pytest.mark.anyio
    async def test_cuts_the_link_sticker_and_its_audio(self, command, yt_dlp, create, from_video):
        await command.run(GroupCommandDataFactory.build(text=f',stic 7s {LINK}'))

        create.assert_awaited_once_with(FakeYtDlp.CLIP, 'full', 0, 7)
        from_video.assert_awaited_once_with(FakeYtDlp.CLIP, 7)

    @pytest.mark.anyio
    async def test_cuts_an_attached_video_and_its_audio(self, command, create, from_video):
        data = GroupCommandDataFactory.build(
            text=',stic 5s', media_type='video', media_source='quoted', media_buffer=self.VIDEO
        )

        await command.run(data)

        create.assert_awaited_once_with(self.VIDEO, 'full', 0, 5)
        from_video.assert_awaited_once_with(self.VIDEO, 5)

    @pytest.mark.anyio
    async def test_goes_with_the_other_options(self, command, yt_dlp, create):
        data = GroupCommandDataFactory.build(text=f',stic circle 3s mute {LINK} | Pack | Autor')

        messages = await command.run(data)

        create.assert_awaited_once_with(FakeYtDlp.CLIP, 'circle', 0, 3)
        content = messages[0].content
        assert (content.pack, content.author, content.audio) == ('Pack', 'Autor', None)

    @pytest.mark.anyio
    async def test_is_not_the_quality(self, command, yt_dlp, create):
        await command.run(GroupCommandDataFactory.build(text=f',stic 50 10s {LINK}'))

        create.assert_awaited_once_with(FakeYtDlp.CLIP, 'full', 50, 10)

    @pytest.mark.anyio
    @pytest.mark.parametrize('token', ['0s', '11s', '7.5s'])
    async def test_an_invalid_length_is_the_pack_name(self, command, yt_dlp, token):
        messages = await command.run(GroupCommandDataFactory.build(text=f',stic {token} {LINK}'))

        args = yt_dlp.clip_args()
        assert (args[args.index('--download-sections') + 1], messages[0].content.pack) == (
            '*0-10',
            token,
        )


class TestExclusive:
    @pytest.mark.parametrize(
        ('fields', 'expected'),
        [
            ({'text': f',stic {LINK}'}, True),
            ({'text': ',stic', 'quoted_text': LINK}, True),
            ({'text': f',stic {LINK}', 'media_type': 'video', 'media_source': 'quoted'}, False),
            ({'text': ',stic', 'media_type': 'image', 'media_source': 'direct'}, False),
            ({'text': ',stic', 'quoted_text': 'sem link'}, False),
        ],
        ids=['link', 'quoted-link', 'media-and-link', 'media', 'nothing'],
    )
    def test_only_a_link_download_runs_alone(self, command, fields, expected):
        assert command.is_exclusive(GroupCommandDataFactory.build(**fields)) is expected
