import asyncio
from datetime import UTC, date, datetime

import pytest
from fakeredis import FakeServer
from fakeredis.aioredis import FakeRedis
from structlog.testing import capture_logs

from bot.application.usage_counter import UsageCounter
from bot.domain.commands.base import CommandConfig, CommandScope
from bot.domain.models.chat_config import ChatKey, ChatType
from bot.domain.models.usage import Usage
from bot.infrastructure.usage_store import SqlUsageStore
from tests.factories.command_data import GroupCommandDataFactory, PrivateCommandDataFactory

D20 = CommandConfig(name='d20')
GROUP = '1@g.us'
CHAT = ChatKey('whatsapp', GROUP, ChatType.GROUP)


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def redis_server():
    return FakeServer()


@pytest.fixture
def store(mocker):
    return mocker.create_autospec(SqlUsageStore, instance=True)


@pytest.fixture
def counter(redis_server, store):
    return UsageCounter(FakeRedis(server=redis_server), store)


def message(message_id: str | None = 'one', **fields):
    return GroupCommandDataFactory(jid=GROUP, message_id=message_id, **fields)


async def settle(counter: UsageCounter) -> None:
    await asyncio.gather(*counter._counting)


async def saved(counter: UsageCounter, store) -> list[Usage]:
    await settle(counter)
    await counter.copy()
    return [usage for call in store.save.await_args_list for usage in call.args[1]]


class TestCount:
    @pytest.mark.anyio
    async def test_adds_up_each_message(self, counter, store):
        counter.record(D20, message('one'))
        counter.record(D20, message('two'))

        assert await saved(counter, store) == [Usage(CHAT, 'd20', 2)]

    @pytest.mark.anyio
    async def test_counts_a_redelivered_message_once(self, counter, store):
        counter.record(D20, message())
        await settle(counter)

        counter.record(D20, message())

        assert await saved(counter, store) == [Usage(CHAT, 'd20', 1)]

    @pytest.mark.anyio
    async def test_counts_every_command_the_agent_ran_for_one_message(self, counter, store):
        counter.record(D20, message())
        counter.record(CommandConfig(name='oi'), message())

        usages = await saved(counter, store)

        assert {usage.command for usage in usages} == {'d20', 'oi'}

    @pytest.mark.anyio
    async def test_counts_a_message_without_an_id(self, counter, store):
        counter.record(D20, message(None))

        assert await saved(counter, store) == [Usage(CHAT, 'd20', 1)]

    @pytest.mark.anyio
    async def test_keeps_the_platforms_apart(self, counter, store):
        counter.record(D20, message(platform='discord'))

        [usage] = await saved(counter, store)

        assert usage.chat.platform == 'discord'

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('config', 'data'),
        [
            (D20, PrivateCommandDataFactory()),
            (CommandConfig(name='dev', scope=CommandScope.DEV), message()),
        ],
    )
    async def test_leaves_out_private_chats_and_commands_of_devs(
        self, counter, store, config, data
    ):
        counter.record(config, data)

        assert await saved(counter, store) == []

    @pytest.mark.anyio
    async def test_a_redis_outage_only_loses_the_count(self, counter, redis_server):
        redis_server.connected = False

        with capture_logs() as logs:
            counter.record(D20, message())
            await settle(counter)

        assert [log['event'] for log in logs] == ['usage_not_counted']


class TestCopy:
    @pytest.mark.anyio
    async def test_dates_by_the_day_in_brazil(self, counter, store, mocker):
        clock = mocker.patch('bot.application.usage_counter.datetime')
        clock.now.side_effect = datetime(2026, 12, 27, 2, tzinfo=UTC).astimezone
        counter.record(D20, message())
        await settle(counter)

        await counter.copy()

        store.save.assert_awaited_once_with(date(2026, 12, 26), [Usage(CHAT, 'd20', 1)])

    @pytest.mark.anyio
    async def test_leaves_postgres_alone_when_nothing_new_was_counted(self, counter, store):
        counter.record(D20, message())
        await saved(counter, store)
        store.save.reset_mock()

        await counter.copy()

        store.save.assert_not_awaited()

    @pytest.mark.anyio
    async def test_saves_the_whole_day_again_after_a_new_count(self, counter, store):
        counter.record(D20, message('one'))
        await saved(counter, store)
        store.save.reset_mock()

        counter.record(D20, message('two'))

        assert await saved(counter, store) == [Usage(CHAT, 'd20', 2)]

    @pytest.mark.anyio
    async def test_a_command_counted_during_the_copy_waits_for_the_next(self, counter, store):
        async def count_another(*_: object) -> None:
            store.save.side_effect = None
            counter.record(D20, message('two'))
            await settle(counter)

        counter.record(D20, message('one'))
        await settle(counter)
        store.save.side_effect = count_another

        await counter.copy()

        assert await saved(counter, store) == [Usage(CHAT, 'd20', 1), Usage(CHAT, 'd20', 2)]

    @pytest.mark.anyio
    async def test_tries_again_after_postgres_was_down(self, counter, store, mocker):
        second_try = asyncio.Event()
        store.save.side_effect = [OSError('down'), None]
        waits: list[float] = []

        async def pause(seconds: float) -> None:
            waits.append(seconds)
            if len(waits) > 1:
                second_try.set()
                await asyncio.Event().wait()

        counter.record(D20, message())
        await settle(counter)
        mocker.patch('bot.application.usage_counter.asyncio.sleep', pause)

        with capture_logs() as logs:
            loop = asyncio.create_task(counter.run())
            async with asyncio.timeout(5):
                await second_try.wait()
            loop.cancel()

        assert [log['event'] for log in logs] == ['usage_copy_failed']
        assert waits == [UsageCounter.COPY_SECONDS] * 2
        assert [call.args[1] for call in store.save.await_args_list] == [
            [Usage(CHAT, 'd20', 1)]
        ] * 2
