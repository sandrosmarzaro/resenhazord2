import httpx

from bot.infrastructure.outside.http_session import HttpSession


class HttpClient:
    @classmethod
    async def get(cls, url: str, **kwargs) -> httpx.Response:
        return await HttpSession.client().get(url, **kwargs)

    @classmethod
    async def post(cls, url: str, **kwargs) -> httpx.Response:
        return await HttpSession.client().post(url, **kwargs)

    @classmethod
    async def get_buffer(cls, url: str, **kwargs) -> bytes:
        response = await HttpSession.client().get(url, **kwargs)
        response.raise_for_status()
        return response.content
