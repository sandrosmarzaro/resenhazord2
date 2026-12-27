from http import HTTPStatus

import httpx
import pytest

from bot.adapters.http.app import app
from bot.infrastructure.outside.media_links import MediaLinks


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def links(tmp_path):
    links = MediaLinks(base_url='http://core', secret=b's' * 32, spool=tmp_path)
    app.state.media_links = links
    yield links
    del app.state.media_links


async def _get(url: str, headers: dict[str, str] | None = None) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='http://core') as client:
        return await client.get(url, headers=headers)


class TestServesMedia:
    @pytest.mark.anyio
    async def test_streams_the_file_behind_a_valid_link(self, links):
        url = await links.publish(b'video-bytes')

        response = await _get(url)

        assert response.status_code == HTTPStatus.OK
        assert response.content == b'video-bytes'

    @pytest.mark.anyio
    async def test_serves_a_range_for_a_retried_fetch(self, links):
        url = await links.publish(b'video-bytes')

        response = await _get(url, {'Range': 'bytes=6-10'})

        assert response.status_code == HTTPStatus.PARTIAL_CONTENT
        assert response.content == b'bytes'


class TestRefusesMedia:
    @pytest.mark.anyio
    async def test_refuses_a_forged_link(self, links):
        url = await links.publish(b'video-bytes')

        response = await _get(url.replace('sig=', 'sig=0'))

        assert response.status_code == HTTPStatus.NOT_FOUND

    @pytest.mark.anyio
    async def test_refuses_everything_while_links_are_off(self):
        response = await _get(f'/media/{"a" * 32}?exp=1&sig=x')

        assert response.status_code == HTTPStatus.NOT_FOUND
