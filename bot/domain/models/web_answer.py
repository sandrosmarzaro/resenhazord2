from dataclasses import dataclass
from enum import StrEnum


class AnswerKind(StrEnum):
    REPLY = 'reply'
    # The bot has the command, but only runs it in a group.
    GROUP_ONLY = 'group_only'
    UNKNOWN = 'unknown'
    OFF = 'off'


@dataclass(frozen=True)
class Part:
    text: str = ''
    image: bytes | None = None
    audio: bytes | None = None


@dataclass(frozen=True)
class WebAnswer:
    kind: AnswerKind
    parts: tuple[Part, ...] = ()
    # The command that was asked for. Empty when there is none, or none to speak of.
    command: str = ''
