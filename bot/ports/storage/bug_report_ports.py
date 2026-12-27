from typing import Any, Protocol


class ExecutionsPort(Protocol):
    async def find(self, platform: str, chat: str, message_id: str) -> dict[str, Any] | None: ...


class IssueFilingsPort(Protocol):
    async def claim(self, key: str) -> str | None:
        """None when the key is free, else the filed issue's URL or FILING_IN_PROGRESS."""
        ...

    async def settle(self, key: str, url: str) -> None: ...

    async def release(self, key: str) -> None: ...
