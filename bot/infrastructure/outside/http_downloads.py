from pathlib import Path

import anyio

from bot.domain.exceptions import ResponseTooLargeError
from bot.infrastructure.outside.http_session import HttpSession


class HttpDownloads:
    """Files read as they stream, so one over the limit is never held whole."""

    @classmethod
    async def get_capped(cls, url: str, max_bytes: int) -> bytes:
        async with HttpSession.client().stream('GET', url) as response:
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
        async with HttpSession.client().stream('GET', url, **kwargs) as response:
            response.raise_for_status()
            written = 0
            async with await anyio.open_file(file, 'wb') as output:
                async for chunk in response.aiter_bytes():
                    written += len(chunk)
                    if written > max_bytes:
                        raise ResponseTooLargeError(max_bytes)
                    await output.write(chunk)
