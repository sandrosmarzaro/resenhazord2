import asyncio
from datetime import UTC, date, datetime

import pytest
from sqlalchemy.exc import SQLAlchemyError
from structlog.testing import capture_logs

from bot.application.agent.curation import Curation
from bot.domain.shared.command_registry import CommandRegistry
from bot.infrastructure.agent.curation_store import SqlCurationInbox


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def store(mocker):
    return mocker.create_autospec(SqlCurationInbox, instance=True)


@pytest.fixture
def sleeps(mocker):
    # Lets the first wait through and stops the loop at the second.
    waits = mocker.AsyncMock(side_effect=[None, asyncio.CancelledError])
    return mocker.patch('bot.application.agent.curation.asyncio.sleep', waits)


class TestRun:
    @pytest.mark.anyio
    async def test_drops_what_is_older_than_thirty_days_every_day(self, store, sleeps, mocker):
        clock = mocker.patch('bot.domain.models.agent.curation_item.datetime')
        clock.now.side_effect = datetime(2026, 12, 31, 12, tzinfo=UTC).astimezone
        curation = Curation(store, mocker.Mock(), CommandRegistry(), None)

        with pytest.raises(asyncio.CancelledError):
            await curation.run()

        assert store.expire.await_args_list == [mocker.call(date(2026, 12, 1))] * 2
        sleeps.assert_awaited_with(86_400)

    @pytest.mark.anyio
    @pytest.mark.parametrize('error', [SQLAlchemyError(), ConnectionRefusedError()])
    async def test_tries_again_the_next_day_after_a_failure(self, store, sleeps, mocker, error):
        store.expire.side_effect = [error, None]
        curation = Curation(store, mocker.Mock(), CommandRegistry(), None)

        with capture_logs() as logs, pytest.raises(asyncio.CancelledError):
            await curation.run()

        assert [(log['event'], log['error']) for log in logs] == [
            ('curation_sweep_failed', type(error).__name__)
        ]
        assert store.expire.await_count == 2
