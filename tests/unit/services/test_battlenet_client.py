from http import HTTPStatus

import httpx
import pytest

from bot.domain.services.game.battlenet_client import BattleNetClient
from tests.wiring import wired


class TestToken:
    @pytest.mark.anyio
    async def test_without_credentials_there_is_none(self):
        assert await wired(BattleNetClient).token() is None

    @pytest.mark.anyio
    async def test_a_refused_token_is_asked_again(self, respx_mock):
        client = wired(BattleNetClient, bnet_id='id', bnet_secret='secret')
        respx_mock.post(client.TOKEN_URL).mock(
            side_effect=[
                httpx.Response(200, json={'access_token': token, 'expires_in': 86400})
                for token in ('first', 'second')
            ]
        )
        respx_mock.get(url__startswith=client.CARDS_URL.partition('?')[0]).respond(
            HTTPStatus.UNAUTHORIZED
        )
        token = await client.token()

        with pytest.raises(httpx.HTTPStatusError):
            await client.cards(token, {'page': 1})

        assert (token, await client.token()) == ('first', 'second')
