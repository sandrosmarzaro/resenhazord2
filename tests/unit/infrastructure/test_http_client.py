import anyio
import httpx
import pytest
import respx

from bot.domain.exceptions import ResponseTooLargeError
from bot.infrastructure.outside.http_client import HttpClient
from bot.infrastructure.outside.http_downloads import HttpDownloads
from bot.infrastructure.outside.http_session import HttpSession


@pytest.fixture(autouse=True)
def reset_client():
    HttpSession.reset()
    yield
    HttpSession.reset()


class TestGet:
    @pytest.mark.anyio
    async def test_passes_url_and_returns_response(self):
        with respx.mock() as mock:
            mock.get('https://api.example.com/ping').respond(200, text='pong')

            response = await HttpClient.get('https://api.example.com/ping')

        assert response.status_code == httpx.codes.OK
        assert response.text == 'pong'

    @pytest.mark.anyio
    async def test_tolerates_headers_none(self):
        with respx.mock() as mock:
            mock.get('https://api.example.com/ping').respond(200)

            await HttpClient.get('https://api.example.com/ping', headers=None)

    @pytest.mark.anyio
    async def test_merges_caller_headers(self):
        with respx.mock() as mock:
            route = mock.get('https://api.example.com/ping').respond(200)

            await HttpClient.get('https://api.example.com/ping', headers={'X-Test': 'yes'})

        assert route.calls.last.request.headers['X-Test'] == 'yes'


class TestPost:
    @pytest.mark.anyio
    async def test_tolerates_headers_none(self):
        with respx.mock() as mock:
            mock.post('https://api.example.com/ping').respond(200)

            await HttpClient.post('https://api.example.com/ping', headers=None)


class TestTimeouts:
    def test_connect_gives_up_before_the_read_timeout(self):
        timeout = HttpSession.client().timeout

        assert timeout.connect < timeout.read


class TestRetries:
    URL = 'https://api.example.com/slow'

    @pytest.fixture
    def anyio_backend(self):
        # httpx-retries backs off with asyncio.sleep, so a retry only runs on asyncio.
        return 'asyncio'

    @pytest.mark.anyio
    async def test_does_not_retry_a_read_timeout(self, respx_mock):
        route = respx_mock.get(self.URL).mock(side_effect=httpx.ReadTimeout('hung'))

        with pytest.raises(httpx.ReadTimeout):
            await HttpClient.get(self.URL)

        assert route.call_count == 1

    @pytest.mark.anyio
    async def test_retries_a_connect_error(self, respx_mock):
        route = respx_mock.get(self.URL).mock(
            side_effect=[httpx.ConnectError('refused'), httpx.Response(200)]
        )

        response = await HttpClient.get(self.URL)

        assert (response.status_code, route.call_count) == (httpx.codes.OK, 2)


class TestDownload:
    URL = 'https://media.example.com/video.mp4'

    @staticmethod
    def _chunks(sent: list[bytes], count: int):
        # No Content-Length: the body arrives in chunks of unknown total size.
        async def stream():
            for _ in range(count):
                sent.append(b'video')
                yield b'video'

        return stream()

    @pytest.mark.anyio
    async def test_writes_the_body_to_the_file(self, respx_mock, tmp_path):
        respx_mock.get(self.URL).mock(return_value=httpx.Response(200, content=b'video-bytes'))
        file = tmp_path / 'video'

        await HttpDownloads.download(self.URL, file, max_bytes=1024)

        assert file.read_bytes() == b'video-bytes'

    @pytest.mark.anyio
    async def test_stops_and_removes_the_file_once_past_the_cap(self, respx_mock, tmp_path):
        sent: list[bytes] = []
        respx_mock.get(self.URL).mock(
            return_value=httpx.Response(200, content=self._chunks(sent, count=10))
        )
        file = tmp_path / 'video'

        with pytest.raises(ResponseTooLargeError):
            await HttpDownloads.download(self.URL, file, max_bytes=len(b'video') * 2)

        assert (len(sent), file.exists()) == (3, False)

    @pytest.mark.anyio
    async def test_leaves_no_file_when_the_server_fails(self, respx_mock, tmp_path):
        respx_mock.get(self.URL).mock(return_value=httpx.Response(404))
        file = tmp_path / 'video'

        with pytest.raises(httpx.HTTPStatusError):
            await HttpDownloads.download(self.URL, file, max_bytes=1024)

        assert not file.exists()

    @pytest.mark.anyio
    async def test_leaves_no_file_when_cancelled_mid_stream(self, respx_mock, tmp_path):
        streaming = anyio.Event()
        never_released = anyio.Event()

        async def stream():
            yield b'video'
            streaming.set()
            await never_released.wait()

        respx_mock.get(self.URL).mock(return_value=httpx.Response(200, content=stream()))
        file = tmp_path / 'video'

        async with anyio.create_task_group() as task_group:
            task_group.start_soon(HttpDownloads.download, self.URL, file, 1024)
            await streaming.wait()
            task_group.cancel_scope.cancel()

        assert not file.exists()


class TestGetCapped:
    @pytest.mark.anyio
    async def test_reads_what_fits(self):
        with respx.mock() as mock:
            mock.get('https://example.com/a.png').respond(content=b'12345')

            assert await HttpDownloads.get_capped('https://example.com/a.png', 5) == b'12345'

    @pytest.mark.anyio
    async def test_gives_up_on_what_does_not(self):
        with respx.mock() as mock:
            mock.get('https://example.com/a.png').respond(content=b'123456')

            with pytest.raises(ResponseTooLargeError):
                await HttpDownloads.get_capped('https://example.com/a.png', 5)
