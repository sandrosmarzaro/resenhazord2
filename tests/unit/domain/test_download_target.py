import os

import pytest

from bot.data.media.download_errors import FILE_TOO_LARGE_MESSAGE
from bot.domain.exceptions import DownloadError
from bot.domain.models.media.download_target import DownloadTarget
from bot.infrastructure.outside.media_spool import MediaSpool

PLATFORM_CAP = 25 * DownloadTarget.MIB


class TestForReply:
    def test_takes_the_platforms_cap_and_the_spool(self, tmp_path):
        target = DownloadTarget.for_reply(tmp_path, PLATFORM_CAP)

        assert target == DownloadTarget(PLATFORM_CAP, tmp_path)

    def test_sends_inline_without_a_spool(self):
        target = DownloadTarget.for_reply(None, PLATFORM_CAP)

        assert target == DownloadTarget(DownloadTarget.INLINE_MAX_BYTES)

    def test_sends_inline_when_the_platform_sets_no_cap(self, tmp_path):
        target = DownloadTarget.for_reply(tmp_path, None)

        assert target == DownloadTarget(DownloadTarget.INLINE_MAX_BYTES)


class TestInline:
    def test_reads_the_file_back_as_bytes(self):
        target = DownloadTarget.for_reply()

        with target.file() as file:
            file.write_bytes(b'video')
            kept = target.keep(file)

        assert kept == b'video'

    def test_removes_the_file_once_done(self):
        with DownloadTarget.for_reply().file() as file:
            file.write_bytes(b'video')

        assert not file.parent.exists()


class TestSpooled:
    def test_keeps_the_file_in_the_spool(self, tmp_path):
        target = DownloadTarget.for_reply(tmp_path, PLATFORM_CAP)

        with target.file() as file:
            file.write_bytes(b'video')
            kept = target.keep(file)

        assert (kept, kept.parent, kept.exists()) == (file, tmp_path, True)

    def test_restarts_the_files_age_so_the_sweep_keeps_it_for_the_reply(self, tmp_path):
        # yt-dlp's --mtime dates a download from the server's Last-Modified.
        target = DownloadTarget.for_reply(tmp_path, PLATFORM_CAP)
        with target.file() as file:
            file.write_bytes(b'video')
            os.utime(file, (0, 0))
            kept = target.keep(file)

        MediaSpool(tmp_path).sweep()

        assert kept.exists()

    def test_makes_the_spool_when_it_is_missing(self, tmp_path):
        target = DownloadTarget.for_reply(tmp_path / 'spool', PLATFORM_CAP)

        with target.file() as file:
            pass

        assert file.parent.is_dir()


class TestOverTheCap:
    @pytest.mark.parametrize('spool', [True, False], ids=['spooled', 'inline'])
    def test_removes_a_file_over_the_cap_as_too_large(self, tmp_path, spool):
        target = DownloadTarget(len(b'video') - 1, tmp_path if spool else None)

        with target.file() as file:
            file.write_bytes(b'video')
            with pytest.raises(DownloadError) as error:
                target.keep(file)

        assert (error.value.user_message, file.exists()) == (FILE_TOO_LARGE_MESSAGE, False)
