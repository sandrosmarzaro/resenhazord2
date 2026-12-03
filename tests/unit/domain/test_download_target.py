from bot.domain.commands.base import Platform
from bot.domain.models.download_target import DownloadTarget


class TestForReply:
    def test_takes_whatsapps_cap_and_the_spool_on_whatsapp(self, tmp_path):
        target = DownloadTarget.for_reply(tmp_path, Platform.WHATSAPP)

        assert target == DownloadTarget(DownloadTarget.REFERENCE_MAX_BYTES, tmp_path)

    def test_sends_inline_without_a_spool(self):
        target = DownloadTarget.for_reply(None, Platform.WHATSAPP)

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
        target = DownloadTarget.for_reply(tmp_path, Platform.WHATSAPP)

        with target.file() as file:
            file.write_bytes(b'video')
            kept = target.keep(file)

        assert (kept, kept.parent, kept.exists()) == (file, tmp_path, True)

    def test_makes_the_spool_when_it_is_missing(self, tmp_path):
        target = DownloadTarget.for_reply(tmp_path / 'spool', Platform.WHATSAPP)

        with target.file() as file:
            pass

        assert file.parent.is_dir()
