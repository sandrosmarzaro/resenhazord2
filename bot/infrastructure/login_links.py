import json
import secrets
from dataclasses import asdict
from typing import ClassVar

from redis.asyncio import Redis

from bot.domain.exceptions import CommandError
from bot.domain.models.member_session import MemberSession


class TooManyLinksError(CommandError):
    def __init__(self) -> None:
        super().__init__('Você já pediu links demais. Espera uns 10 minutos e tenta de novo. ⏳')


class LoginLinks:
    """Single-use tokens that ,login sends and the panel trades for a session (ADR 0014)."""

    TTL_SECONDS: ClassVar[int] = 300
    MAX_LINKS: ClassVar[int] = 3
    LIMIT_SECONDS: ClassVar[int] = 600
    _TOKEN_BYTES: ClassVar[int] = 32
    _KEY_PREFIX: ClassVar[str] = 'login'
    _COUNT_PREFIX: ClassVar[str] = 'login_count'

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def create(self, session: MemberSession) -> str:
        await self._count(session.sub)
        # Hex, since chats read the _ and * around other tokens as formatting.
        token = secrets.token_hex(self._TOKEN_BYTES)
        await self._redis.set(self._key(token), json.dumps(asdict(session)), ex=self.TTL_SECONDS)
        return token

    async def redeem(self, token: str) -> MemberSession | None:
        # GETDEL reads and spends the token at once, so two requests can't both use it.
        stored = await self._redis.getdel(self._key(token))
        if stored is None:
            return None
        return MemberSession.from_claims(json.loads(stored))

    async def _count(self, sub: str) -> None:
        key = f'{self._COUNT_PREFIX}:{sub}'
        async with self._redis.pipeline(transaction=True) as pipeline:
            pipeline.set(key, 0, ex=self.LIMIT_SECONDS, nx=True)
            pipeline.incr(key)
            _, links = await pipeline.execute()
        if links > self.MAX_LINKS:
            raise TooManyLinksError

    def _key(self, token: str) -> str:
        return f'{self._KEY_PREFIX}:{token}'
