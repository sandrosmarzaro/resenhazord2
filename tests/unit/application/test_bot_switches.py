import asyncio

import pytest
from sqlalchemy.exc import SQLAlchemyError
from structlog.testing import capture_logs

from bot.application.bot_switches import BotSwitches
from bot.domain.commands.base import Platform
from bot.domain.models.switches import Flag, Maintenance, Switches
from bot.infrastructure.switch_store import SqlSwitchStore

OFF = Flag('short', enabled=False)
LOADED = Switches((OFF,))


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def store(mocker):
    store = mocker.create_autospec(SqlSwitchStore, instance=True)
    store.load.return_value = LOADED
    return store


@pytest.fixture
def switches(store):
    return BotSwitches(store)


class TestChanges:
    @pytest.mark.anyio
    async def test_a_flag_is_saved_and_takes_effect(self, switches, store):
        await switches.set_flag('owner', OFF)

        store.set_flag.assert_awaited_once_with('owner', OFF)
        assert switches.current == LOADED

    @pytest.mark.anyio
    @pytest.mark.parametrize('existed', [True, False])
    async def test_a_cleared_flag_says_if_it_existed(self, switches, store, existed):
        store.clear_flag.return_value = existed

        assert await switches.clear_flag('owner', 'short', Platform.ALL) is existed
        store.clear_flag.assert_awaited_once_with('owner', 'short', Platform.ALL)
        assert switches.current == LOADED

    @pytest.mark.anyio
    async def test_maintenance_is_saved_and_takes_effect(self, switches, store):
        maintenance = Maintenance(enabled=True, message='Já volto.')

        await switches.set_maintenance('owner', maintenance)

        store.set_maintenance.assert_awaited_once_with('owner', maintenance)
        assert switches.current == LOADED

    @pytest.mark.anyio
    async def test_a_reload_from_before_the_change_does_not_undo_it(self, switches, store):
        reading, release = asyncio.Event(), asyncio.Event()

        async def load():
            if reading.is_set():
                return LOADED
            reading.set()
            await release.wait()
            return Switches()

        store.load.side_effect = load
        old = asyncio.create_task(switches.reload())
        await reading.wait()
        change = asyncio.create_task(switches.set_flag('owner', OFF))
        release.set()
        await asyncio.gather(old, change)

        assert switches.current == LOADED


class TestOutage:
    @pytest.mark.anyio
    @pytest.mark.parametrize('error', [SQLAlchemyError(), OSError()])
    async def test_keeps_the_last_copy(self, switches, store, error):
        await switches.reload()
        store.load.side_effect = error

        with capture_logs() as logs:
            assert await switches.reload() is False

        assert switches.current == LOADED
        assert logs[0]['event'] == 'switches_reload_failed'

    def test_everything_is_on_with_no_copy(self, switches):
        assert switches.current == Switches()


class TestRun:
    @pytest.mark.anyio
    async def test_tries_again_sooner_after_a_failure(self, switches, store, mocker):
        store.load.side_effect = [OSError(), LOADED]
        sleep = mocker.patch(
            'bot.application.bot_switches.asyncio.sleep',
            side_effect=[None, asyncio.CancelledError],
        )

        with pytest.raises(asyncio.CancelledError):
            await switches.run()

        waits = [call.args[0] for call in sleep.await_args_list]
        assert waits == [BotSwitches.RETRY_SECONDS, BotSwitches.RELOAD_SECONDS]
