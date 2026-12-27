from dataclasses import dataclass, field


@dataclass(frozen=True)
class MentionList:
    name: str
    members: list[str]
    nicknames: list[str] = field(default_factory=list)
