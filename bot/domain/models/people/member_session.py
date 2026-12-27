from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Any, Self


class MemberRole(StrEnum):
    ADMIN = 'admin'
    DEV = 'dev'
    MEMBER = 'member'


@dataclass(frozen=True)
class MemberSession:
    """A person in one group, or in none until they choose it (ADR 0014)."""

    sub: str
    # platform:native_id, with the id empty while no group was chosen.
    chat: str
    role: MemberRole
    login_at: int
    # The group's name, for the screen.
    name: str = ''

    @classmethod
    def from_claims(cls, claims: Mapping[str, Any]) -> Self:
        return cls(
            sub=claims['sub'],
            chat=claims['chat'],
            role=MemberRole(claims['role']),
            login_at=claims['login_at'],
            # Sessions made before v2.31.0 have none.
            name=claims.get('name', ''),
        )

    @property
    def platform(self) -> str:
        return self.chat.partition(':')[0]

    @property
    def native_id(self) -> str:
        return self.chat.partition(':')[2]

    @property
    def person(self) -> str:
        return self.sub.removeprefix(f'{self.platform}:')

    def at(self, native_id: str) -> Self:
        return replace(self, chat=f'{self.platform}:{native_id}')
