import pytest

from bot.infrastructure.mongo.dev_list_store import DevForms, MongoDevCheck, MongoDevList
from bot.infrastructure.mongo.mongodb import MongoDBConnection

PHONE = '5527900000003@s.whatsapp.net'
LID = '123456789012345@lid'


@pytest.fixture
async def service(mongo_uri):
    MongoDBConnection.reset()
    MongoDBConnection.configure(mongo_uri, 'dev_list_test')
    await MongoDBConnection.collection(DevForms.COLLECTION).delete_many({})

    yield MongoDevList()

    await MongoDBConnection.close()


async def store_legacy(*jids: str) -> None:
    collection = MongoDBConnection.collection(DevForms.COLLECTION)
    await collection.insert_many([{'_id': jid} for jid in jids])


class TestAdd:
    @pytest.mark.anyio
    @pytest.mark.parametrize('sender', [PHONE, LID])
    async def test_a_dev_is_recognized_by_either_form(self, service, sender):
        await service.add([PHONE, LID])

        assert await MongoDevCheck().is_dev(sender) is True

    @pytest.mark.anyio
    async def test_a_dev_is_listed_once(self, service):
        await service.add([PHONE, LID])

        assert await service.list_all() == [PHONE]

    @pytest.mark.anyio
    async def test_reports_a_dev_already_added(self, service):
        await service.add([PHONE, LID])

        assert await service.add([PHONE, LID]) is False

    @pytest.mark.anyio
    async def test_adding_the_phone_number_alone_keeps_the_lid(self, service):
        await service.add([PHONE, LID])

        await service.add([PHONE])

        assert await MongoDevCheck().is_dev(LID) is True

    @pytest.mark.anyio
    async def test_merges_the_entries_stored_apart(self, service):
        await store_legacy(LID, '123456789012345@s.whatsapp.net', PHONE)

        await service.add([PHONE, LID])

        assert await service.list_all() == [PHONE]


class TestRemove:
    @pytest.mark.anyio
    @pytest.mark.parametrize('known', [PHONE, LID, '123456789012345@s.whatsapp.net'])
    async def test_one_form_revokes_both(self, service, known):
        await service.add([PHONE, LID])

        removed = await service.remove([known])

        assert removed is True
        assert await MongoDevCheck().is_dev(PHONE) is False
        assert await MongoDevCheck().is_dev(LID) is False

    @pytest.mark.anyio
    async def test_keeps_the_other_devs(self, service):
        await service.add([PHONE, LID])
        await service.add(['discord:42'])

        await service.remove([PHONE])

        assert await service.list_all() == ['discord:42']

    @pytest.mark.anyio
    async def test_reports_nobody_removed(self, service):
        assert await service.remove([PHONE]) is False
