from dataclasses import dataclass


@dataclass(frozen=True)
class RetrievedExample:
    text: str
    command: str
    score: float = 0.0
    # Its id in the index, when that isn't the text itself.
    key: str = ''
