from dataclasses import dataclass, field
from typing import ClassVar


@dataclass
class TextContent:
    text: str
    mentions: list[str] = field(default_factory=list)
    type: str = 'text'

    buffer: ClassVar[None] = None

    def to_dict(self) -> dict:
        d: dict = {'type': self.type, 'text': self.text}
        if self.mentions:
            d['mentions'] = self.mentions
        return d
