from dataclasses import dataclass
from typing import ClassVar


@dataclass
class RawContent:
    content: dict
    type: str = 'raw'

    buffer: ClassVar[None] = None

    def to_dict(self) -> dict:
        return {'type': self.type, 'content': self.content}
