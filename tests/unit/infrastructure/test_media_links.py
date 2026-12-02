import os
from urllib.parse import parse_qs, urlsplit

import pytest

from bot.infrastructure.media_links import MediaLinkError, MediaLinks

NOW = 1_800_000_000.0


def _links(tmp_path, now: float = NOW) -> MediaLinks:
    return MediaLinks(
        base_url='http://10.0.0.2:8000',
        secret=b's' * 32,
        spool=tmp_path,
        clock=lambda: now,
    )


async def _publish(links: MediaLinks, data: bytes = b'video') -> tuple[str, int, str]:
    url = urlsplit(await links.publish(data))
    query = parse_qs(url.query)
    return url.path.removeprefix('/media/'), int(query['exp'][0]), query['sig'][0]


@pytest.fixture
def anyio_backend():
    return 'asyncio'


class TestPublish:
    @pytest.mark.anyio
    async def test_links_the_spooled_bytes_on_the_core(self, tmp_path):
        url = await _links(tmp_path).publish(b'video')

        assert url.startswith('http://10.0.0.2:8000/media/')

    @pytest.mark.anyio
    async def test_expires_the_link_after_the_ttl(self, tmp_path):
        _, expires, _ = await _publish(_links(tmp_path))

        assert expires == int(NOW) + MediaLinks.TTL_SECONDS


class TestOpen:
    @pytest.mark.anyio
    async def test_opens_the_spooled_file_for_a_valid_link(self, tmp_path):
        links = _links(tmp_path)
        media_id, expires, signature = await _publish(links)

        path = links.open(media_id, expires, signature)

        assert path.read_bytes() == b'video'

    @pytest.mark.anyio
    async def test_refuses_a_forged_signature(self, tmp_path):
        links = _links(tmp_path)
        media_id, expires, _ = await _publish(links)

        with pytest.raises(MediaLinkError):
            links.open(media_id, expires, 'f' * 64)

    @pytest.mark.anyio
    async def test_refuses_a_signature_that_is_not_ascii(self, tmp_path):
        links = _links(tmp_path)
        media_id, expires, _ = await _publish(links)

        with pytest.raises(MediaLinkError):
            links.open(media_id, expires, 'é' * 64)

    @pytest.mark.anyio
    async def test_refuses_a_link_whose_expiry_was_pushed_back(self, tmp_path):
        links = _links(tmp_path)
        media_id, expires, signature = await _publish(links)

        with pytest.raises(MediaLinkError):
            links.open(media_id, expires + 3600, signature)

    @pytest.mark.anyio
    async def test_refuses_an_expired_link(self, tmp_path):
        media_id, expires, signature = await _publish(_links(tmp_path))
        later = _links(tmp_path, now=NOW + MediaLinks.TTL_SECONDS + 1)

        with pytest.raises(MediaLinkError):
            later.open(media_id, expires, signature)

    def test_refuses_an_id_that_is_not_one_it_made(self, tmp_path):
        links = _links(tmp_path)

        with pytest.raises(MediaLinkError):
            links.open('../../etc/passwd', int(NOW) + 60, 'f' * 64)

    @pytest.mark.anyio
    async def test_refuses_a_valid_link_whose_file_was_swept(self, tmp_path):
        links = _links(tmp_path)
        media_id, expires, signature = await _publish(links)
        (tmp_path / media_id).unlink()

        with pytest.raises(MediaLinkError):
            links.open(media_id, expires, signature)


class TestSweep:
    @pytest.mark.anyio
    async def test_removes_files_past_the_ttl(self, tmp_path):
        links = _links(tmp_path)
        media_id, _, _ = await _publish(links)
        stale = NOW - MediaLinks.TTL_SECONDS - 1
        os.utime(tmp_path / media_id, (stale, stale))

        links.sweep()

        assert not (tmp_path / media_id).exists()

    @pytest.mark.anyio
    async def test_keeps_files_within_the_ttl(self, tmp_path):
        links = _links(tmp_path)
        media_id, _, _ = await _publish(links)
        os.utime(tmp_path / media_id, (NOW, NOW))

        links.sweep()

        assert (tmp_path / media_id).exists()
