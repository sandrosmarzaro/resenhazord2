from collections.abc import Callable
from typing import Protocol


class ProcessPort(Protocol):
    async def __call__(
        self, *args: str, timeout_seconds: float, error: Callable[[str], Exception]
    ) -> tuple[bytes, bytes]: ...
