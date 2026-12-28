from dataclasses import astuple

import pytest
from sqlalchemy import text

from bot.application.chats.dev_roster import DevRoster
from bot.domain.models.command.config import Platform
from bot.domain.models.people.dev import Dev
from bot.infrastructure.database.audit_store import SqlAuditStore
from bot.infrastructure.database.database import Database
from bot.infrastructure.database.models import Base
from bot.infrastructure.mongo.dev_list_store import MongoDevList
from bot.infrastructure.mongo.mongodb import MongoDBConnection

IDS = ['5511@s.whatsapp.net', '77@lid']
DEV = Dev('5511@s.whatsapp.net', Platform.WHATSAPP)


@pytest.fixture
async def roster(mongo_uri, postgres_url):
    MongoDBConnection.reset()
    MongoDBConnection.configure(mongo_uri, db_name='dev_roster_test')
    await MongoDBConnection.client().drop_database('dev_roster_test')
    Database.reset()
    Database.configure(postgres_url)
    async with Database.engine().begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.execute(text('TRUNCATE audit_entry'))
    devs = MongoDevList()
    yield DevRoster(devs, devs, SqlAuditStore.around)
    await Database.close()
    await MongoDBConnection.close()


async def audit() -> list[tuple]:
    return [astuple(entry.change) for entry in reversed(await SqlAuditStore().latest())]


class TestAdd:
    @pytest.mark.anyio
    async def test_is_known_by_either_id_and_recorded_once(self, roster):
        await roster.add('owner', IDS)
        await roster.add('owner', IDS)

        assert await roster.all() == [DEV]
        assert await roster.has_any(['88@lid', '77@lid']) is True
        assert await roster.has_any(['88@lid']) is False
        assert await audit() == [('owner', 'dev.add', 'whatsapp', None, {'ids': IDS})]

    @pytest.mark.anyio
    async def test_a_change_that_cannot_be_recorded_does_not_happen(self, roster, mocker):
        mocker.patch.object(SqlAuditStore, 'record', side_effect=OSError('postgres down'))

        with pytest.raises(OSError, match='postgres down'):
            await roster.add('owner', IDS)

        assert await roster.all() == []


class TestRemove:
    @pytest.mark.anyio
    async def test_leaves_under_every_id_and_is_recorded_once(self, roster):
        await roster.add('owner', IDS)

        assert await roster.remove('owner', DEV) is True
        assert await roster.remove('owner', DEV) is False

        assert await roster.has_any(IDS) is False
        assert [action for _, action, *_ in await audit()] == ['dev.add', 'dev.remove']
