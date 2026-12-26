from http import HTTPStatus

import httpx
import pytest
from fastapi import FastAPI

from bot.adapters.http.app import allow_panel

PANEL = 'https://panel.test'


@pytest.fixture
def anyio_backend():
    return 'asyncio'


async def _preflight(allowed: str, origin: str) -> httpx.Response:
    api = FastAPI()
    allow_panel(api, allowed)
    transport = httpx.ASGITransport(app=api)
    async with httpx.AsyncClient(transport=transport, base_url='https://api.test') as client:
        return await client.options(
            '/v1/auth/exchange',
            headers={
                'Origin': origin,
                'Access-Control-Request-Method': 'POST',
                'Access-Control-Request-Headers': 'content-type',
            },
        )


class TestPreflight:
    @pytest.mark.anyio
    async def test_the_panel_may_send_its_cookie(self):
        response = await _preflight(PANEL, PANEL)

        assert response.status_code == HTTPStatus.OK
        assert response.headers['access-control-allow-origin'] == PANEL
        assert response.headers['access-control-allow-credentials'] == 'true'

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('allowed', 'origin'), [(PANEL, 'https://evil.test'), ('', PANEL), ('', 'null')]
    )
    async def test_no_other_origin_is_allowed(self, allowed, origin):
        response = await _preflight(allowed, origin)

        assert 'access-control-allow-origin' not in response.headers
