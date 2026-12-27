import pytest
from pymongo.errors import DuplicateKeyError

from bot.infrastructure.mongo.idempotent_counter import IdempotentCounter

CLASH = DuplicateKeyError('counter')


class TestIncrement:
    @pytest.mark.anyio
    async def test_counts_when_another_message_creates_the_counter_first(
        self, mock_mongodb_collection
    ):
        collection = mock_mongodb_collection('borges')
        collection.find_one_and_update.side_effect = [CLASH, {'nargas': 2}]

        assert await IdempotentCounter('borges', 'nargas').increment('MSG-2') == 2

        retry = collection.find_one_and_update.await_args_list[-1]
        assert retry.args[1]['$inc'] == {'nargas': 1}

    @pytest.mark.anyio
    async def test_a_message_already_counted_reads_the_total(self, mock_mongodb_collection):
        collection = mock_mongodb_collection('borges')
        collection.find_one_and_update.side_effect = [CLASH, CLASH, {'nargas': 2}]

        assert await IdempotentCounter('borges', 'nargas').increment('MSG-1') == 2

        read = collection.find_one_and_update.await_args_list[-1]
        assert read.args[1] == {'$inc': {'nargas': 0}}
