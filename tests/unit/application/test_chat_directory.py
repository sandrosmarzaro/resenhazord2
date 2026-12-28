import asyncio
from uuid import UUID

import pytest

from bot.application.chats.chat_directory import ChatDirectory, ChatUnavailableError
from bot.application.chats.chat_refresh import keep_refreshed, refresh_all
from bot.domain.models.chats.known_chat import KnownChat
from bot.domain.models.command.config import Platform
from bot.infrastructure.database.chat_store import SqlChatStore

CHAT = KnownChat(UUID(int=1), Platform.TELEGRAM, '-1', 'Bola')


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def store(mocker):
    store = mocker.create_autospec(SqlChatStore, instance=True)
    store.names.return_value = {'-1': 'Bola'}
    return store


@pytest.fixture
def lister(mocker):
    return mocker.AsyncMock(return_value={'-1': 'Bola', '-2': 'Resenha'})


@pytest.fixture
def leaver(mocker):
    return mocker.AsyncMock()


@pytest.fixture
def directory(store, lister, leaver):
    directory = ChatDirectory(store)
    directory.register(Platform.TELEGRAM, lister, leaver)
    return directory


class TestRefresh:
    @pytest.mark.anyio
    async def test_saves_what_the_platform_lists(self, directory, store, lister):
        assert await directory.refresh(Platform.TELEGRAM, '-2', '-1')

        lister.assert_awaited_once_with(['-1', '-2'])
        store.replace.assert_awaited_once_with(Platform.TELEGRAM, lister.return_value)

    @pytest.mark.anyio
    async def test_keeps_the_last_list_when_the_platform_fails(self, directory, store, lister):
        lister.side_effect = OSError

        assert await directory.refresh(Platform.TELEGRAM) is False

        store.replace.assert_not_awaited()

    @pytest.mark.anyio
    async def test_a_group_joined_during_an_outage_is_asked_about_until_it_ends(
        self, directory, lister
    ):
        lister.side_effect = [OSError, {'-1': 'Bola', '-2': 'Resenha'}, {}]
        await directory.refresh(Platform.TELEGRAM, '-2')

        await directory.refresh(Platform.TELEGRAM)
        await directory.refresh(Platform.TELEGRAM)

        asked = [call.args[0] for call in lister.await_args_list]
        assert asked == [['-1', '-2'], ['-1', '-2'], ['-1']]

    @pytest.mark.anyio
    async def test_tells_which_platforms_did_not_answer(self, directory, mocker):
        directory.register(Platform.WHATSAPP, mocker.AsyncMock(side_effect=OSError), mocker.Mock())

        assert await refresh_all(directory) == [Platform.WHATSAPP]


class TestLeave:
    @pytest.mark.anyio
    async def test_leaves_and_then_records_it(self, directory, store, leaver):
        await directory.leave('owner', CHAT)

        leaver.assert_awaited_once_with('-1')
        store.leave.assert_awaited_once_with('owner', CHAT)

    @pytest.mark.anyio
    async def test_records_nothing_when_the_platform_refuses(self, directory, store, leaver):
        leaver.side_effect = OSError

        with pytest.raises(ChatUnavailableError):
            await directory.leave('owner', CHAT)

        store.leave.assert_not_awaited()

    @pytest.mark.anyio
    async def test_can_not_leave_through_a_platform_that_is_down(self, store):
        directory = ChatDirectory(store)

        with pytest.raises(ChatUnavailableError):
            await directory.leave('owner', CHAT)


class TestRun:
    @pytest.mark.anyio
    async def test_refreshes_a_platform_once_connected_and_then_when_due(
        self, directory, store, lister, mocker
    ):
        now = mocker.patch('bot.application.chats.chat_directory.monotonic', return_value=1.0)
        ticks: asyncio.Queue[None] = asyncio.Queue()
        slept: asyncio.Queue[None] = asyncio.Queue()

        async def tick(_seconds):
            slept.put_nowait(None)
            await ticks.get()

        mocker.patch('bot.application.chats.chat_directory.asyncio.sleep', tick)
        running = asyncio.create_task(keep_refreshed(directory))
        await slept.get()
        assert lister.await_count == 1

        for elapsed, reads in ((ChatDirectory.RETRY_SECONDS, 1), (86_400, 2)):
            now.return_value = 1.0 + elapsed
            ticks.put_nowait(None)
            await slept.get()
            assert lister.await_count == reads

        running.cancel()
        await asyncio.gather(running, return_exceptions=True)

    @pytest.mark.anyio
    async def test_a_platform_may_connect_while_another_is_read(
        self, directory, store, lister, leaver, mocker
    ):
        listed = lister.return_value
        slept = asyncio.Event()

        async def connect_another(_known):
            directory.register(Platform.DISCORD, lister, leaver)
            return listed

        async def sleep_forever(_seconds):
            slept.set()
            await asyncio.Event().wait()

        lister.side_effect = connect_another
        mocker.patch('bot.application.chats.chat_directory.asyncio.sleep', sleep_forever)

        running = asyncio.create_task(keep_refreshed(directory))
        await asyncio.wait(
            [running, asyncio.create_task(slept.wait())], return_when='FIRST_COMPLETED'
        )

        assert not running.done()
        running.cancel()
        await asyncio.gather(running, return_exceptions=True)
