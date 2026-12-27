from dataclasses import dataclass, field
from typing import ClassVar

from bot.infrastructure.outside.http_client import HttpClient


@dataclass(frozen=True)
class Turnstile:
    """Cloudflare's check that a visitor isn't a script."""

    URL: ClassVar[str] = 'https://challenges.cloudflare.com/turnstile/v0/siteverify'
    TIMEOUT_SECONDS: ClassVar[float] = 5

    site_key: str
    # Sentry records local variables by their repr.
    secret: str = field(repr=False)

    async def passed(self, token: str, address: str) -> bool:
        response = await HttpClient.post(
            self.URL,
            json={'secret': self.secret, 'response': token, 'remoteip': address},
            timeout=self.TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        return response.json().get('success') is True
