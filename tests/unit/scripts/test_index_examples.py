import pytest

from bot.domain.models.retrieved_example import RetrievedExample
from bot.settings import Settings
from scripts import index_examples


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def retriever(mocker):
    # Nothing here may reach the index, the database or the commands' own services.
    mocker.patch.object(
        index_examples, 'register_all_commands'
    ).return_value.registry.get_all = list
    mocker.patch.object(index_examples.Database, 'close')
    factory = mocker.patch.object(index_examples, 'UpstashExampleRetriever')
    retriever = factory.from_credentials.return_value
    retriever.index_examples = mocker.AsyncMock()
    return retriever


class TestIndexExampleBank:
    @pytest.mark.anyio
    async def test_keeps_what_the_owner_approved(self, retriever, mocker):
        approved = RetrievedExample('toca rock', ',música rock', key='item-1')
        store = mocker.patch.object(index_examples, 'SqlCurationStore').return_value
        store.examples = mocker.AsyncMock(return_value=[approved])

        await index_examples.index_example_bank(Settings(_env_file=None))

        [bank] = retriever.index_examples.await_args.args
        assert approved in bank
        assert len(bank) > 1

    @pytest.mark.anyio
    async def test_deletes_nothing_when_the_database_is_down(self, retriever, mocker):
        store = mocker.patch.object(index_examples, 'SqlCurationStore').return_value
        store.examples = mocker.AsyncMock(side_effect=ConnectionRefusedError)

        with pytest.raises(ConnectionRefusedError):
            await index_examples.index_example_bank(Settings(_env_file=None))

        retriever.index_examples.assert_not_awaited()
