import asyncio

import pytest
from redis.asyncio import Redis

from bot.application.chats.people import People
from bot.composition import whatsapp
from bot.composition.runtime import Runtime
from bot.domain.commands.fun.oi import OiCommand
from bot.domain.models.command.config import Platform
from bot.domain.models.people.member_session import MemberRole
from bot.infrastructure.agent.agent_rate_limiter import AgentRateLimiter
from bot.infrastructure.broker.broker_links import BrokerConnectionError
from bot.infrastructure.broker.command_inbox import RedisCommandInbox
from bot.infrastructure.outside.media_links import MediaLinks


@pytest.fixture
def anyio_backend():
    return 'asyncio'


def _core(mocker, *commands):
    return mocker.Mock(registry=mocker.Mock(commands=commands))


def _runtime(mocker, **parts) -> Runtime:
    unused = {name: mocker.Mock() for name in ('chats', 'announcements')}
    return Runtime(**{**unused, 'core': _core(mocker), 'people': People(), **parts})


class TestConnect:
    @pytest.fixture
    def broker(self, mocker):
        broker = mocker.AsyncMock()
        mocker.patch.object(whatsapp, 'RabbitBroker', return_value=broker)
        return broker

    @pytest.fixture
    def consumers(self, mocker):
        command_consumer = mocker.patch.object(whatsapp, 'CommandConsumer')
        command_consumer.return_value.start = mocker.AsyncMock()
        group_consumer = mocker.patch.object(whatsapp, 'GroupEventConsumer')
        group_consumer.return_value.start = mocker.AsyncMock()
        return command_consumer, group_consumer

    @pytest.fixture(autouse=True)
    def birthday_scheduler(self, mocker):
        scheduler = mocker.patch.object(whatsapp, 'BirthdayScheduler')
        scheduler.return_value.run = mocker.AsyncMock()
        return scheduler

    @pytest.mark.anyio
    async def test_raises_when_broker_unavailable_so_it_is_retried(self, settings, broker, mocker):
        broker.connect.side_effect = BrokerConnectionError('down')
        parts = _runtime(mocker)

        with pytest.raises(BrokerConnectionError):
            await whatsapp.connect_whatsapp(settings, parts)

    @pytest.mark.anyio
    async def test_closes_the_half_open_broker_when_consumers_fail(
        self, settings, broker, consumers, mocker
    ):
        command_consumer, _ = consumers
        command_consumer.return_value.start.side_effect = RuntimeError('declare failed')
        parts = _runtime(mocker)

        with pytest.raises(RuntimeError):
            await whatsapp.connect_whatsapp(settings, parts)

        broker.close.assert_awaited_once_with()

    @pytest.mark.anyio
    async def test_wires_whatsapp_port_and_consumers_when_connected(
        self, settings, mocker, broker, consumers
    ):
        command_consumer, group_consumer = consumers
        client = mocker.patch.object(whatsapp, 'broker_whatsapp')
        command = OiCommand()
        core = _core(mocker, command)
        people = People()

        await whatsapp.connect_whatsapp(settings, _runtime(mocker, core=core, people=people))

        assert command.whatsapp is client.return_value
        assert people.whatsapp is client.return_value
        command_consumer.return_value.start.assert_awaited_once_with()
        group_consumer.return_value.start.assert_awaited_once_with()

    @pytest.mark.anyio
    async def test_answers_who_is_admin_through_the_gateway(
        self, settings, mocker, broker, consumers
    ):
        client = mocker.patch.object(whatsapp, 'broker_whatsapp').return_value
        admin = {'id': '5511@s.whatsapp.net', 'admin': 'admin'}
        client.lookups.group_metadata = mocker.AsyncMock(return_value={'participants': [admin]})
        core = _core(mocker)

        await whatsapp.connect_whatsapp(settings, _runtime(mocker, core=core))

        platform, standing, other_id = core.roles.register.call_args.args
        assert platform is Platform.WHATSAPP
        assert await standing('120363@g.us', '5511@s.whatsapp.net') is MemberRole.ADMIN
        assert await other_id('120363@g.us', '5511@s.whatsapp.net') is None

    @pytest.mark.anyio
    async def test_names_the_groups_through_the_gateway(self, settings, mocker, broker, consumers):
        client = mocker.patch.object(whatsapp, 'broker_whatsapp').return_value
        client.lookups.group_metadata = mocker.AsyncMock(return_value={'subject': 'Resenha'})
        core = _core(mocker)

        await whatsapp.connect_whatsapp(settings, _runtime(mocker, core=core))

        platform, lookup = core.group_names.register.call_args.args
        assert platform is Platform.WHATSAPP
        assert await lookup('120363@g.us') == 'Resenha'

    @pytest.mark.anyio
    async def test_lists_and_leaves_the_groups_through_the_gateway(
        self, settings, mocker, broker, consumers
    ):
        client = mocker.patch.object(whatsapp, 'broker_whatsapp').return_value
        client.lookups.group_list = mocker.AsyncMock(
            return_value=[{'id': '1@g.us', 'subject': 'Bola'}]
        )
        chats = mocker.Mock()

        await whatsapp.connect_whatsapp(settings, _runtime(mocker, chats=chats))

        platform, lister, leaver = chats.register.call_args.args
        assert platform is Platform.WHATSAPP
        assert await lister([]) == {'1@g.us': 'Bola'}
        assert leaver is client.actions.group_leave

    @pytest.mark.anyio
    async def test_handler_runs_the_agent_throttled_by_redis(
        self, settings, mocker, broker, consumers
    ):
        mocker.patch.object(settings, 'redis_url', 'redis://cache')
        from_url = mocker.patch.object(AgentRateLimiter, 'from_url')
        throttled = mocker.patch.object(whatsapp, 'ThrottledAgent')
        handler = mocker.patch.object(whatsapp, 'CommandHandler')
        devs = mocker.patch.object(whatsapp, 'MongoDevCheck')
        core = _core(mocker)

        await whatsapp.connect_whatsapp(settings, _runtime(mocker, core=core))

        from_url.assert_called_once_with('redis://cache')
        throttled.assert_called_once_with(core.agent, from_url.return_value)
        handler.assert_called_once_with(
            core.registry, throttled.return_value, core.config, devs.return_value
        )

    @pytest.mark.anyio
    async def test_agent_runs_unthrottled_without_redis(self, settings, mocker, broker, consumers):
        mocker.patch.object(settings, 'redis_url', '')
        throttled = mocker.patch.object(whatsapp, 'ThrottledAgent')
        core = _core(mocker)

        await whatsapp.connect_whatsapp(settings, _runtime(mocker, core=core))

        throttled.assert_called_once_with(core.agent, None)

    @pytest.mark.anyio
    async def test_consumer_skips_redeliveries_through_the_redis_inbox(
        self, settings, mocker, broker, consumers
    ):
        command_consumer, _ = consumers
        mocker.patch.object(settings, 'redis_url', 'redis://cache')
        from_url = mocker.patch.object(RedisCommandInbox, 'from_url')
        handler = mocker.patch.object(whatsapp, 'CommandHandler')

        core = _core(mocker)

        await whatsapp.connect_whatsapp(settings, _runtime(mocker, core=core))

        from_url.assert_called_once_with('redis://cache')
        command_consumer.assert_called_once_with(
            broker.messages,
            handler.return_value,
            core.executions,
            inbox=from_url.return_value,
            media_links=None,
        )

    @pytest.mark.anyio
    async def test_consumer_runs_without_inbox_without_redis(
        self, settings, mocker, broker, consumers
    ):
        command_consumer, _ = consumers
        mocker.patch.object(settings, 'redis_url', '')
        handler = mocker.patch.object(whatsapp, 'CommandHandler')

        core = _core(mocker)

        await whatsapp.connect_whatsapp(settings, _runtime(mocker, core=core))

        command_consumer.assert_called_once_with(
            broker.messages, handler.return_value, core.executions, inbox=None, media_links=None
        )

    @pytest.mark.anyio
    async def test_consumer_publishes_media_by_reference_once_links_are_on(
        self, settings, mocker, broker, consumers
    ):
        command_consumer, _ = consumers
        mocker.patch.object(settings, 'redis_url', '')
        handler = mocker.patch.object(whatsapp, 'CommandHandler')
        links = mocker.Mock(spec=MediaLinks)

        core = _core(mocker)

        await whatsapp.connect_whatsapp(settings, _runtime(mocker, core=core, media_links=links))

        command_consumer.assert_called_once_with(
            broker.messages, handler.return_value, core.executions, inbox=None, media_links=links
        )

    @pytest.mark.anyio
    async def test_scheduler_claims_greetings_in_redis(
        self, settings, mocker, broker, consumers, birthday_scheduler
    ):
        mocker.patch.object(settings, 'redis_url', 'redis://cache')
        from_url = mocker.patch.object(Redis, 'from_url')
        client = mocker.patch.object(whatsapp, 'broker_whatsapp')

        await whatsapp.connect_whatsapp(settings, _runtime(mocker))

        from_url.assert_called_with('redis://cache')
        birthday_scheduler.assert_called_once_with(
            client.return_value, from_url.return_value, mocker.ANY
        )

    @pytest.mark.anyio
    async def test_scheduler_runs_without_redis(
        self, settings, mocker, broker, consumers, birthday_scheduler
    ):
        mocker.patch.object(settings, 'redis_url', '')
        client = mocker.patch.object(whatsapp, 'broker_whatsapp')

        await whatsapp.connect_whatsapp(settings, _runtime(mocker))

        birthday_scheduler.assert_called_once_with(client.return_value, None, mocker.ANY)

    @pytest.mark.anyio
    async def test_shutdown_stops_the_scheduler_and_closes_the_broker(
        self, settings, mocker, broker, consumers, birthday_scheduler
    ):
        started = asyncio.Event()
        cancelled = asyncio.Event()

        async def run_until_cancelled():
            started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancelled.set()
                raise

        birthday_scheduler.return_value.run = run_until_cancelled
        shutdown = await whatsapp.connect_whatsapp(settings, _runtime(mocker))
        await started.wait()

        await shutdown()

        assert cancelled.is_set()
        broker.close.assert_awaited_once_with()
