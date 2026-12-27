from http import HTTPStatus
from time import monotonic

import structlog

from bot.ports.outside.http_port import HttpPort

logger = structlog.get_logger()


class BattleNetClient:
    """Hearthstone's cards, with a token kept until it is about to expire."""

    CARDS_URL = 'https://us.api.blizzard.com/hearthstone/cards?locale=pt_BR'
    TOKEN_URL = 'https://oauth.battle.net/token'
    TOKEN_EXPIRY_MARGIN_SECONDS = 60

    def __init__(self, http: HttpPort, *, bnet_id: str = '', bnet_secret: str = '') -> None:
        self._http = http
        self._bnet_id = bnet_id
        self._bnet_secret = bnet_secret
        self._token: str | None = None
        self._token_expires_at = 0.0

    async def cards(self, token: str, params: dict[str, int]) -> dict:
        headers = {'Authorization': f'Bearer {token}'}
        response = await self._http.get(self.CARDS_URL, headers=headers, params=params)
        if response.status_code == HTTPStatus.UNAUTHORIZED:
            self._token = None
        response.raise_for_status()
        return response.json()

    async def token(self) -> str | None:
        if self._token and monotonic() < self._token_expires_at:
            return self._token

        if not self._bnet_id or not self._bnet_secret:
            return None

        requested_at = monotonic()
        try:
            response = await self._http.post(
                self.TOKEN_URL,
                content=b'grant_type=client_credentials',
                headers={'Content-Type': 'application/x-www-form-urlencoded'},
                auth=(self._bnet_id, self._bnet_secret),
            )
            response.raise_for_status()
            body = response.json()
            token, lifetime = body['access_token'], body['expires_in']
        except Exception:
            logger.exception('upstream_failed', upstream='battle.net')
            return None
        self._token = token
        self._token_expires_at = requested_at + lifetime - self.TOKEN_EXPIRY_MARGIN_SECONDS
        return self._token
