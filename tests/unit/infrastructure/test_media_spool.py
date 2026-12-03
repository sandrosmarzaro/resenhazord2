import os

from bot.infrastructure.media_links import MediaLinks
from bot.infrastructure.media_spool import MediaSpool

NOW = 1_800_000_000.0
STALE = NOW - MediaLinks.TTL_SECONDS - 1


def _spool(tmp_path) -> MediaSpool:
    return MediaSpool(tmp_path, clock=lambda: NOW)


class TestSweep:
    def test_removes_files_past_the_link_ttl(self, tmp_path):
        stale = tmp_path / 'video'
        stale.write_bytes(b'video')
        os.utime(stale, (STALE, STALE))

        _spool(tmp_path).sweep()

        assert not stale.exists()

    def test_keeps_files_within_the_link_ttl(self, tmp_path):
        fresh = tmp_path / 'video'
        fresh.write_bytes(b'video')
        os.utime(fresh, (NOW, NOW))

        _spool(tmp_path).sweep()

        assert fresh.exists()

    def test_skips_a_file_that_goes_while_it_sweeps(self, tmp_path):
        # yt-dlp renames and removes its own files in the spool as it downloads.
        (tmp_path / 'fragment.part').symlink_to(tmp_path / 'gone')
        leftover = tmp_path / 'leftover.part'
        leftover.write_bytes(b'video')
        os.utime(leftover, (STALE, STALE))

        _spool(tmp_path).sweep()

        assert not leftover.exists()
