from dataclasses import dataclass


@dataclass(frozen=True)
class MentionList:
    name: str
    members: list[str]
