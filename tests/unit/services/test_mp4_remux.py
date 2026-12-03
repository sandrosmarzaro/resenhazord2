import io
import shutil
import subprocess
from pathlib import Path

import anyio
import pytest
from PIL import Image

from bot.domain.exceptions import VideoRemuxError
from bot.domain.models.contents.video_content import VideoFileContent
from bot.domain.models.message import BotMessage
from bot.domain.services.mp4_remux import Mp4Remux
from bot.domain.services.video_thumbnail import VideoThumbnail

FFMPEG = 'bot.domain.services.mp4_remux.asyncio.create_subprocess_exec'


@pytest.fixture
def fake_ffmpeg(mocker):
    def install(output: bytes, returncode: int = 0):
        process = mocker.AsyncMock(returncode=returncode)
        process.communicate.return_value = (b'', b'Invalid data found')

        def run(*args, **_kwargs):
            Path(args[-1]).write_bytes(output)
            return process

        return mocker.patch(FFMPEG, side_effect=run)

    return install


@pytest.fixture
def source(tmp_path):
    path = tmp_path / 'source'
    path.write_bytes(b'm4v-mp4')
    return path


class TestRemux:
    @pytest.mark.anyio
    async def test_rewrites_the_source_file_into_the_target_file(self, fake_ffmpeg, source):
        ffmpeg = fake_ffmpeg(b'isom-mp4')
        target = source.with_suffix('.mp4')

        await Mp4Remux.remux(source, target)

        args = ffmpeg.call_args.args
        assert (args[args.index('-i') + 1], args[-1]) == (str(source), str(target))

    @pytest.mark.anyio
    async def test_copies_the_streams_into_a_faststart_mp4(self, fake_ffmpeg, source):
        ffmpeg = fake_ffmpeg(b'isom-mp4')

        await Mp4Remux.remux(source, source.with_suffix('.mp4'))

        args = ffmpeg.call_args.args
        assert args[args.index('-i') + 2 : -1] == ('-c', 'copy', '-movflags', '+faststart')

    @pytest.mark.anyio
    async def test_opens_only_a_local_mp4(self, fake_ffmpeg, source):
        ffmpeg = fake_ffmpeg(b'isom-mp4')

        await Mp4Remux.remux(source, source.with_suffix('.mp4'))

        args = ffmpeg.call_args.args
        assert args[: args.index('-i')] == (
            'ffmpeg',
            '-v',
            'error',
            '-protocol_whitelist',
            'file',
            '-format_whitelist',
            'mov',
        )


class TestErrors:
    @pytest.mark.anyio
    async def test_raises_when_ffmpeg_fails(self, fake_ffmpeg, source):
        fake_ffmpeg(b'', returncode=1)
        target = source.with_suffix('.mp4')

        with pytest.raises(VideoRemuxError):
            await Mp4Remux.remux(source, target)

    @pytest.mark.anyio
    async def test_kills_ffmpeg_when_it_hangs(self, mocker, source):
        never = anyio.Event()

        async def hang(*_args):
            await never.wait()

        process = mocker.MagicMock(communicate=hang)
        mocker.patch(FFMPEG, return_value=process)
        mocker.patch.object(Mp4Remux, '_TIMEOUT_SECONDS', 0.01)
        target = source.with_suffix('.mp4')

        with pytest.raises(VideoRemuxError):
            await Mp4Remux.remux(source, target)
        process.kill.assert_called_once_with()


def _encode(path: Path) -> Path:
    subprocess.run(
        ['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=duration=1', str(path)],
        check=True,
    )
    return path


# CI runners have no ffmpeg; the argv tests above cover the same branches there.
@pytest.mark.skipif(shutil.which('ffmpeg') is None, reason='ffmpeg is not installed')
class TestOnFfmpeg:
    # A real subprocess needs the asyncio loop the bot runs on.
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.mark.anyio
    async def test_a_remuxed_file_gets_a_thumbnail(self, tmp_path):
        source = _encode(tmp_path / 'source.mp4')
        target = tmp_path / 'video.mp4'
        await Mp4Remux.remux(source, target)
        message = BotMessage(jid='g@g.us', content=VideoFileContent(target))

        await VideoThumbnail.attach(message)

        assert Image.open(io.BytesIO(message.content.jpeg_thumbnail)).width == 32
