from pathlib import Path
from typing import ClassVar

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import AsyncEngine


class SchemaMigrator:
    # Inside the app's process, which spares the core a second slow start of the interpreter.
    ALEMBIC_INI: ClassVar[Path] = Path(__file__).resolve().parents[3] / 'alembic.ini'

    @classmethod
    async def upgrade(cls, engine: AsyncEngine) -> None:
        async with engine.begin() as connection:
            await connection.run_sync(cls._upgrade_to_head)

    @classmethod
    def _upgrade_to_head(cls, connection: Connection) -> None:
        config = Config(cls.ALEMBIC_INI)
        config.attributes['connection'] = connection
        command.upgrade(config, 'head')
