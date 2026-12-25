from dataclasses import dataclass
from enum import StrEnum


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
