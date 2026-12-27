from typing import Protocol


class CounterPort(Protocol):
    async def increment(self, key: str | None) -> int:
        """Counts each key once, so a redelivered message (ADR 0001) adds nothing."""
        ...
