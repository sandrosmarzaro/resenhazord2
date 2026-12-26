import asyncio
from typing import ClassVar

import httpx
import structlog
from upstash_vector import AsyncIndex
from upstash_vector.errors import UpstashError
from upstash_vector.types import Data

from bot.domain.models.retrieved_example import RetrievedExample
from bot.ports.example_index_port import ExampleIndexError

logger = structlog.get_logger()


class UpstashExampleRetriever:
    _RANGE_PAGE_SIZE: ClassVar[int] = 500
    # The client tries four times. Whoever approves an example is waiting for it.
    _ADD_SECONDS: ClassVar[float] = 10.0

    def __init__(self, index: AsyncIndex) -> None:
        self._index = index

    @classmethod
    def from_credentials(cls, url: str, token: str) -> 'UpstashExampleRetriever':
        return cls(AsyncIndex(url=url, token=token))

    async def retrieve(self, query: str, top_k: int) -> list[RetrievedExample]:
        results = await self._index.query(
            data=query, top_k=top_k, include_metadata=True, include_data=True
        )
        return [
            RetrievedExample(
                text=result.data, command=result.metadata['command'], score=result.score
            )
            for result in results
            if result.data is not None and result.metadata is not None
        ]

    async def add(self, example: RetrievedExample) -> None:
        try:
            async with asyncio.timeout(self._ADD_SECONDS):
                await self._index.upsert(vectors=[self._vector(example)])
        # An answer that isn't JSON is a ValueError.
        except (httpx.HTTPError, UpstashError, TimeoutError, ValueError) as error:
            raise ExampleIndexError from error

    async def index_examples(self, examples: list[RetrievedExample]) -> None:
        vectors = [self._vector(example) for example in examples]
        await self._index.upsert(vectors=vectors)
        stale_ids = await self._indexed_ids() - {str(vector.id) for vector in vectors}
        if stale_ids:
            await self._index.delete(ids=sorted(stale_ids))
        logger.info('example_bank_indexed', upserted=len(examples), deleted=len(stale_ids))

    @staticmethod
    def _vector(example: RetrievedExample) -> Data:
        return Data(
            id=example.key or example.text,
            data=example.text,
            metadata={'command': example.command},
        )

    async def _indexed_ids(self) -> set[str]:
        ids: set[str] = set()
        cursor = ''
        while True:
            page = await self._index.range(cursor=cursor, limit=self._RANGE_PAGE_SIZE)
            ids.update(vector.id for vector in page.vectors)
            if not page.next_cursor:
                return ids
            cursor = page.next_cursor
