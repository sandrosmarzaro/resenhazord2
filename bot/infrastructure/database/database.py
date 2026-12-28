from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from bot.infrastructure.observability.database_timings import time_postgres


class Database:
    _POOL_SIZE = 5
    # Neon closes idle connections when it scales to zero.
    _POOL_RECYCLE_SECONDS = 300

    _engine: AsyncEngine | None = None
    _url: str = ''

    @classmethod
    def configure(cls, url: str) -> None:
        cls._engine = None
        cls._url = url

    @classmethod
    def engine(cls) -> AsyncEngine:
        if cls._engine is None:
            cls._engine = create_async_engine(
                cls._url,
                pool_size=cls._POOL_SIZE,
                max_overflow=0,
                pool_pre_ping=True,
                pool_recycle=cls._POOL_RECYCLE_SECONDS,
            )
            time_postgres(cls._engine.sync_engine)
        return cls._engine

    @classmethod
    async def close(cls) -> None:
        if cls._engine is not None:
            await cls._engine.dispose()
        cls._engine = None


def database_session() -> AsyncSession:
    return AsyncSession(Database.engine(), expire_on_commit=False)
