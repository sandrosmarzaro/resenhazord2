from pathlib import Path
from typing import Any, Protocol


class DownloadPort(Protocol):
    async def download(self, url: str, file: Path, max_bytes: int, **kwargs: Any) -> None: ...
