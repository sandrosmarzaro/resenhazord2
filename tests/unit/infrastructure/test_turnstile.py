import json

import httpx
import pytest
import respx

from bot.infrastructure.access.turnstile import Turnstile

TURNSTILE = Turnstile('site', 'secret')


class TestPassed:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('answer', 'passed'), [({'success': True}, True), ({'success': False}, False), ({}, False)]
    )
    async def test_asks_cloudflare(self, answer, passed):
        with respx.mock() as mock:
            route = mock.post(Turnstile.URL).respond(json=answer)

            assert await TURNSTILE.passed('token', '203.0.113.9') is passed

        assert json.loads(route.calls.last.request.content) == {
            'secret': 'secret',
            'response': 'token',
            'remoteip': '203.0.113.9',
        }

    @pytest.mark.anyio
    async def test_fails_when_cloudflare_does(self):
        with respx.mock() as mock:
            mock.post(Turnstile.URL).respond(500)

            with pytest.raises(httpx.HTTPStatusError):
                await TURNSTILE.passed('token', '203.0.113.9')

    def test_never_shows_its_secret(self):
        assert 'secret' not in repr(TURNSTILE)
