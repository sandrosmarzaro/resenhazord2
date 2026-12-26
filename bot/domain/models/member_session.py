from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Self


class MemberRole(StrEnum):
    ADMIN = 'admin'
    DEV = 'dev'
    MEMBER = 'member'


@dataclass(frozen=True)
class MemberSession:
    """A person in one chat, as ,login found them (ADR 0014)."""

    sub: str
    chat: str
    role: MemberRole
    login_at: int

    @classmethod
    def from_claims(cls, claims: Mapping[str, Any]) -> Self:
        return cls(
            sub=claims['sub'],
            chat=claims['chat'],
            role=MemberRole(claims['role']),
            login_at=claims['login_at'],
        )
