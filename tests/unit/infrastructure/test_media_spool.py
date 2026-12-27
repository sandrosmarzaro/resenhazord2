import os
import stat
import tempfile
import uuid

import pytest
from structlog.testing import capture_logs

from bot.infrastructure.outside.media_links import MediaLinks
from bot.infrastructure.outside.media_spool import MediaSpool

NOW = 1_800_000_000.0
STALE = NOW - MediaLinks.TTL_SECONDS - 1
PRIVATE_DIRECTORY = 0o700
LOOSE_DIRECTORY = 0o755


def _spool(tmp_path) -> MediaSpool:
    return MediaSpool(tmp_path, clock=lambda: NOW)


def _spooled(tmp_path, suffix: str = '', mtime: float = STALE):
    path = tmp_path / f'{uuid.uuid4().hex}{suffix}'
    path.write_bytes(b'video')
    os.utime(path, (mtime, mtime))
    return path


class TestSweep:
    def test_removes_files_past_the_link_ttl(self, tmp_path):
        stale = _spooled(tmp_path)

        _spool(tmp_path).sweep()

        assert not stale.exists()

    def test_removes_download_leftovers_past_the_link_ttl(self, tmp_path):
        leftover = _spooled(tmp_path, '.f137.mp4.part-Frag3')

        _spool(tmp_path).sweep()

        assert not leftover.exists()

    def test_keeps_files_within_the_link_ttl(self, tmp_path):
        fresh = _spooled(tmp_path, mtime=NOW)

        _spool(tmp_path).sweep()

        assert fresh.exists()

    @pytest.mark.parametrize(
        'name',
        ['notes.txt', f'{"0" * 32}-backup.sql', f'{"0" * 32}.tar gz'],
        ids=['other', 'id-prefix', 'odd-suffix'],
    )
    def test_leaves_files_the_spool_did_not_make(self, tmp_path, name):
        # MEDIA_SPOOL_DIR is the operator's choice and may hold other files.
        other = tmp_path / name
        other.write_bytes(b'notes')
        os.utime(other, (STALE, STALE))

        _spool(tmp_path).sweep()

        assert other.exists()

    def test_leaves_a_directory_and_sweeps_on(self, tmp_path):
        directory = tmp_path / uuid.uuid4().hex
        directory.mkdir()
        os.utime(directory, (STALE, STALE))
        stale = _spooled(tmp_path)

        _spool(tmp_path).sweep()

        assert (directory.is_dir(), stale.exists()) == (True, False)

    def test_skips_a_file_that_goes_while_it_sweeps(self, tmp_path):
        # yt-dlp renames and removes its own files in the spool as it downloads.
        (tmp_path / f'{uuid.uuid4().hex}.part').symlink_to(tmp_path / 'gone')
        leftover = _spooled(tmp_path, '.part')

        _spool(tmp_path).sweep()

        assert not leftover.exists()


class TestPrivateDefault:
    def test_makes_a_private_directory_in_the_temp_directory(self, mocker, tmp_path):
        mocker.patch.object(tempfile, 'tempdir', str(tmp_path))

        spool = MediaSpool.private_default()

        mode = stat.S_IMODE(spool.path.stat().st_mode)
        assert (spool.path.parent, mode) == (tmp_path, PRIVATE_DIRECTORY)

    def test_finds_what_a_crash_left_after_a_restart(self, mocker, tmp_path):
        mocker.patch.object(tempfile, 'tempdir', str(tmp_path))
        left = _spooled(MediaSpool.private_default().path)

        restarted = MediaSpool.private_default()

        assert list(restarted.path.iterdir()) == [left]

    @pytest.mark.parametrize(
        'claim',
        [
            lambda path, _mocker: path.symlink_to(path.parent, target_is_directory=True),
            lambda path, _mocker: path.write_bytes(b'not a directory'),
            lambda path, _mocker: path.mkdir(mode=LOOSE_DIRECTORY),
            lambda path, mocker: (
                path.mkdir(mode=PRIVATE_DIRECTORY),
                mocker.patch.object(os, 'getuid', return_value=os.getuid() + 1),
            ),
        ],
        ids=['symlink', 'file', 'loose-mode', 'other-owner'],
    )
    def test_falls_back_to_a_fresh_directory_when_the_name_is_taken(self, mocker, tmp_path, claim):
        mocker.patch.object(tempfile, 'tempdir', str(tmp_path))
        taken = tmp_path / MediaSpool.DEFAULT_DIRECTORY
        claim(taken, mocker)

        with capture_logs() as logs:
            spool = MediaSpool.private_default()

        assert (spool.path.parent, spool.path == taken, logs[0]['event']) == (
            tmp_path,
            False,
            'media_spool_default_untrusted',
        )
