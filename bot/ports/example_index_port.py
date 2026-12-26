from typing import Protocol

from bot.domain.models.retrieved_example import RetrievedExample


class ExampleIndexError(Exception):
    """Raised when an example didn't reach the index."""


class ExampleIndexPort(Protocol):
    async def add(self, example: RetrievedExample) -> None: ...
