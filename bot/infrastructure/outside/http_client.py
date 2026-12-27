"""HTTPX client singleton with retry logic — replaces AxiosClient."""

from pathlib import Path

import anyio
import httpx
lazy from httpx_retries import Retry, RetryTransport  # type: ignore[syntax]

from bot.domain.exceptions import ResponseTooLargeError


class HttpClient:
    _client: httpx.AsyncClient | None = None
    _TIMEOUT = httpx.Timeout(30.0, connect=5.0)
    # No read timeout here: a hanging upstream would hold its command for four reads of 30 s.
    _RETRYABLE_ERRORS = (httpx.ConnectTimeout, httpx.NetworkError, httpx.RemoteProtocolError)

    @classmethod
    def client(cls) -> httpx.AsyncClient:
        if cls._client is None:
            retry = Retry(
                total=3,
                backoff_factor=0.5,
                status_forcelist=[502, 503, 504],
                retry_on_exceptions=cls._RETRYABLE_ERRORS,
            )
            transport = RetryTransport(retry=retry)
            cls._client = httpx.AsyncClient(
                timeout=cls._TIMEOUT, transport=transport, follow_redirects=True
            )
        return cls._client

    @classmethod
    async def get(cls, url: str, **kwargs) -> httpx.Response:
        return await cls.client().get(url, **kwargs)

    @classmethod
    async def post(cls, url: str, **kwargs) -> httpx.Response:
        return await cls.client().post(url, **kwargs)

    @classmethod
    async def get_buffer(cls, url: str, **kwargs) -> bytes:
        response = await cls.client().get(url, **kwargs)
        response.raise_for_status()
        return response.content

    @classmethod
    async def get_capped(cls, url: str, max_bytes: int) -> bytes:
        async with cls.client().stream('GET', url) as response:
            response.raise_for_status()
            content = bytearray()
            async for chunk in response.aiter_bytes():
                content += chunk
                if len(content) > max_bytes:
                    raise ResponseTooLargeError(max_bytes)
            return bytes(content)

    @classmethod
    async def download(cls, url: str, file: Path, max_bytes: int, **kwargs) -> None:
        try:
            await cls._stream_to(file, url, max_bytes, **kwargs)
        except BaseException:
            # Shielded, since an await in a cancelled scope is cancelled again.
            with anyio.CancelScope(shield=True):
                await anyio.Path(file).unlink(missing_ok=True)
            raise

    @classmethod
    async def _stream_to(cls, file: Path, url: str, max_bytes: int, **kwargs) -> None:
        # Counted as it streams, so a wrong Content-Length can't slip a larger file.
        async with cls.client().stream('GET', url, **kwargs) as response:
            response.raise_for_status()
            written = 0
            async with await anyio.open_file(file, 'wb') as output:
                async for chunk in response.aiter_bytes():
                    written += len(chunk)
                    if written > max_bytes:
                        raise ResponseTooLargeError(max_bytes)
                    await output.write(chunk)

    @classmethod
    async def close(cls) -> None:
        if cls._client:
            await cls._client.aclose()
            cls._client = None

    @classmethod
    def reset(cls) -> None:
        """Reset client for testing."""
        cls._client = None
