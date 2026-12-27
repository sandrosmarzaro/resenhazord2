from typing import Any, Protocol

import httpx


class HttpPort(Protocol):
    async def get(self, url: str, **kwargs: Any) -> httpx.Response: ...

    async def post(self, url: str, **kwargs: Any) -> httpx.Response: ...

    async def get_buffer(self, url: str, **kwargs: Any) -> bytes: ...
