import json
import secrets
from dataclasses import asdict
from typing import ClassVar

from redis.asyncio import Redis

from bot.domain.models.member_session import MemberRole, MemberSession


class LoginLinks:
    """Single-use tokens that ,login sends and the panel trades for a session (ADR 0014)."""

    TTL_SECONDS: ClassVar[int] = 300
    _TOKEN_BYTES: ClassVar[int] = 32
    _KEY_PREFIX: ClassVar[str] = 'login'

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def create(self, session: MemberSession) -> str:
        token = secrets.token_urlsafe(self._TOKEN_BYTES)
        await self._redis.set(self._key(token), json.dumps(asdict(session)), ex=self.TTL_SECONDS)
        return token

    async def redeem(self, token: str) -> MemberSession | None:
        # GETDEL reads and spends the token at once, so two requests can't both use it.
        stored = await self._redis.getdel(self._key(token))
        if stored is None:
            return None
        fields = json.loads(stored)
        return MemberSession(**{**fields, 'role': MemberRole(fields['role'])})

    def _key(self, token: str) -> str:
        return f'{self._KEY_PREFIX}:{token}'
