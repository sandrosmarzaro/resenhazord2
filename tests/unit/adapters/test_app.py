import asyncio

import pytest
from fakeredis.aioredis import FakeRedis
from fastapi import FastAPI
from structlog.testing import capture_logs

from bot.adapters.http import app
from bot.application.chats.people import People
from bot.application.commands.bot_switches import BotSwitches
from bot.domain.models.command.config import CommandConfig, Platform
from bot.domain.models.people.member_session import MemberRole
from bot.infrastructure.broker.broker import BrokerConnectionError
from bot.infrastructure.platform.platform_supervisor import (
    PlatformAuthenticationError,
    PlatformStatus,
)


@pytest.fixture
def anyio_backend():
    return 'asyncio'


class TestConnectWhatsapp:
    @pytest.fixture
    def broker(self, mocker):
        broker = mocker.AsyncMock()
        mocker.patch.object(app, 'RabbitBroker', return_value=broker)
        return broker

    @pytest.fixture
    def consumers(self, mocker):
        command_consumer = mocker.patch.object(app, 'CommandConsumer')
        command_consumer.return_value.start = mocker.AsyncMock()
        group_consumer = mocker.patch.object(app, 'GroupEventConsumer')
        group_consumer.return_value.start = mocker.AsyncMock()
        return command_consumer, group_consumer

    @pytest.fixture(autouse=True)
    def birthday_scheduler(self, mocker):
        scheduler = mocker.patch.object(app, 'BirthdayScheduler')
        scheduler.return_value.run = mocker.AsyncMock()
        return scheduler

    @pytest.mark.anyio
    async def test_raises_when_broker_unavailable_so_it_is_retried(self, broker, mocker):
        broker.connect.side_effect = BrokerConnectionError('down')
        parts = mocker.Mock(), People(), mocker.Mock(), mocker.Mock()

        with pytest.raises(BrokerConnectionError):
            await app._connect_whatsapp(*parts)

    @pytest.mark.anyio
    async def test_closes_the_half_open_broker_when_consumers_fail(self, broker, consumers, mocker):
        command_consumer, _ = consumers
        command_consumer.return_value.start.side_effect = RuntimeError('declare failed')
        parts = mocker.Mock(), People(), mocker.Mock(), mocker.Mock()

        with pytest.raises(RuntimeError):
            await app._connect_whatsapp(*parts)

        broker.close.assert_awaited_once_with()

    @pytest.mark.anyio
    async def test_wires_whatsapp_port_and_consumers_when_connected(
        self, mocker, broker, consumers
    ):
        command_consumer, group_consumer = consumers
        whatsapp = mocker.patch.object(app, 'BrokerWhatsAppClient')
        core = mocker.Mock()

        people = People()

        await app._connect_whatsapp(core, people, mocker.Mock(), mocker.Mock())

        core.registry.set_whatsapp.assert_called_once_with(whatsapp.return_value)
        assert people.whatsapp is whatsapp.return_value
        command_consumer.return_value.start.assert_awaited_once_with()
        group_consumer.return_value.start.assert_awaited_once_with()

    @pytest.mark.anyio
    async def test_answers_who_is_admin_through_the_gateway(self, mocker, broker, consumers):
        whatsapp = mocker.patch.object(app, 'BrokerWhatsAppClient').return_value
        admin = {'id': '5511@s.whatsapp.net', 'admin': 'admin'}
        whatsapp.group_metadata = mocker.AsyncMock(return_value={'participants': [admin]})
        core = mocker.Mock()

        await app._connect_whatsapp(core, People(), mocker.Mock(), mocker.Mock())

        platform, standing, other_id = core.roles.register.call_args.args
        assert platform is Platform.WHATSAPP
        assert await standing('120363@g.us', '5511@s.whatsapp.net') is MemberRole.ADMIN
        assert await other_id('120363@g.us', '5511@s.whatsapp.net') is None

    @pytest.mark.anyio
    async def test_names_the_groups_through_the_gateway(self, mocker, broker, consumers):
        whatsapp = mocker.patch.object(app, 'BrokerWhatsAppClient').return_value
        whatsapp.group_metadata = mocker.AsyncMock(return_value={'subject': 'Resenha'})
        core = mocker.Mock()

        await app._connect_whatsapp(core, People(), mocker.Mock(), mocker.Mock())

        platform, lookup = core.group_names.register.call_args.args
        assert platform is Platform.WHATSAPP
        assert await lookup('120363@g.us') == 'Resenha'

    @pytest.mark.anyio
    async def test_lists_and_leaves_the_groups_through_the_gateway(self, mocker, broker, consumers):
        whatsapp = mocker.patch.object(app, 'BrokerWhatsAppClient').return_value
        whatsapp.group_list = mocker.AsyncMock(return_value=[{'id': '1@g.us', 'subject': 'Bola'}])
        chats = mocker.Mock()

        await app._connect_whatsapp(mocker.Mock(), People(), chats, mocker.Mock())

        platform, lister, leaver = chats.register.call_args.args
        assert platform is Platform.WHATSAPP
        assert await lister([]) == {'1@g.us': 'Bola'}
        assert leaver is whatsapp.group_leave

    @pytest.mark.anyio
    async def test_handler_runs_the_agent_throttled_by_redis(self, mocker, broker, consumers):
        mocker.patch.object(app.settings, 'redis_url', 'redis://cache')
        from_url = mocker.patch.object(app.AgentRateLimiter, 'from_url')
        throttled = mocker.patch.object(app, 'ThrottledAgent')
        handler = mocker.patch.object(app, 'CommandHandler')
        core = mocker.Mock()

        await app._connect_whatsapp(core, People(), mocker.Mock(), mocker.Mock())

        from_url.assert_called_once_with('redis://cache')
        throttled.assert_called_once_with(core.agent, from_url.return_value)
        handler.assert_called_once_with(core.registry, throttled.return_value, core.config)

    @pytest.mark.anyio
    async def test_agent_runs_unthrottled_without_redis(self, mocker, broker, consumers):
        mocker.patch.object(app.settings, 'redis_url', '')
        throttled = mocker.patch.object(app, 'ThrottledAgent')
        core = mocker.Mock()

        await app._connect_whatsapp(core, People(), mocker.Mock(), mocker.Mock())

        throttled.assert_called_once_with(core.agent, None)

    @pytest.mark.anyio
    async def test_consumer_skips_redeliveries_through_the_redis_inbox(
        self, mocker, broker, consumers
    ):
        command_consumer, _ = consumers
        mocker.patch.object(app.settings, 'redis_url', 'redis://cache')
        from_url = mocker.patch.object(app.RedisCommandInbox, 'from_url')
        handler = mocker.patch.object(app, 'CommandHandler')

        core = mocker.Mock()

        await app._connect_whatsapp(core, People(), mocker.Mock(), mocker.Mock())

        from_url.assert_called_once_with('redis://cache')
        command_consumer.assert_called_once_with(
            broker,
            handler.return_value,
            core.executions,
            inbox=from_url.return_value,
            media_links=None,
        )

    @pytest.mark.anyio
    async def test_consumer_runs_without_inbox_without_redis(self, mocker, broker, consumers):
        command_consumer, _ = consumers
        mocker.patch.object(app.settings, 'redis_url', '')
        handler = mocker.patch.object(app, 'CommandHandler')

        core = mocker.Mock()

        await app._connect_whatsapp(core, People(), mocker.Mock(), mocker.Mock())

        command_consumer.assert_called_once_with(
            broker, handler.return_value, core.executions, inbox=None, media_links=None
        )

    @pytest.mark.anyio
    async def test_consumer_publishes_media_by_reference_once_links_are_on(
        self, mocker, broker, consumers
    ):
        command_consumer, _ = consumers
        mocker.patch.object(app.settings, 'redis_url', '')
        handler = mocker.patch.object(app, 'CommandHandler')
        links = mocker.Mock(spec=app.MediaLinks)

        core = mocker.Mock()

        await app._connect_whatsapp(core, People(), mocker.Mock(), mocker.Mock(), links)

        command_consumer.assert_called_once_with(
            broker, handler.return_value, core.executions, inbox=None, media_links=links
        )

    @pytest.mark.anyio
    async def test_scheduler_claims_greetings_in_redis(
        self, mocker, broker, consumers, birthday_scheduler
    ):
        mocker.patch.object(app.settings, 'redis_url', 'redis://cache')
        from_url = mocker.patch.object(app.Redis, 'from_url')
        whatsapp = mocker.patch.object(app, 'BrokerWhatsAppClient')

        await app._connect_whatsapp(mocker.Mock(), People(), mocker.Mock(), mocker.Mock())

        from_url.assert_called_with('redis://cache')
        birthday_scheduler.assert_called_once_with(
            whatsapp.return_value, from_url.return_value, mocker.ANY
        )

    @pytest.mark.anyio
    async def test_scheduler_runs_without_redis(
        self, mocker, broker, consumers, birthday_scheduler
    ):
        mocker.patch.object(app.settings, 'redis_url', '')
        whatsapp = mocker.patch.object(app, 'BrokerWhatsAppClient')

        await app._connect_whatsapp(mocker.Mock(), People(), mocker.Mock(), mocker.Mock())

        birthday_scheduler.assert_called_once_with(whatsapp.return_value, None, mocker.ANY)

    @pytest.mark.anyio
    async def test_shutdown_stops_the_scheduler_and_closes_the_broker(
        self, mocker, broker, consumers, birthday_scheduler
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
        shutdown = await app._connect_whatsapp(
            mocker.Mock(), People(), mocker.Mock(), mocker.Mock()
        )
        await started.wait()

        await shutdown()

        assert cancelled.is_set()
        broker.close.assert_awaited_once_with()


class TestConnectTelegram:
    @pytest.mark.anyio
    async def test_starts_the_bot_and_hands_back_its_stop(self, mocker):
        mocker.patch.object(app.settings, 'telegram_token', 'token')
        mocker.patch.object(app.settings, 'telegram_bot_username', 'resenhazord_bot')
        telegram_bot = mocker.patch.object(app, 'TelegramBot')
        telegram_bot.return_value.start = mocker.AsyncMock()

        core = mocker.Mock()

        chats = mocker.Mock()

        shutdown = await app._connect_telegram(core, chats, mocker.Mock())

        telegram_bot.assert_called_once_with('token', 'resenhazord_bot', core, chats)
        telegram_bot.return_value.start.assert_awaited_once_with()
        assert shutdown == telegram_bot.return_value.stop
        core.roles.register.assert_called_once_with(
            Platform.TELEGRAM, telegram_bot.return_value.standing
        )
        core.group_names.register.assert_called_once_with(
            Platform.TELEGRAM, telegram_bot.return_value.group_name
        )
        chats.register.assert_called_once_with(
            Platform.TELEGRAM, telegram_bot.return_value.groups, telegram_bot.return_value.leave
        )


class TestConnectDiscord:
    @pytest.mark.anyio
    async def test_registers_commands_logs_in_and_hands_back_its_stop(self, mocker):
        mocker.patch.object(app.settings, 'discord_token', 'token')
        mocker.patch.object(app.settings, 'discord_server_guild_id', '123')
        discord_bot = mocker.patch.object(app, 'DiscordBot')
        discord_bot.return_value.start = mocker.AsyncMock()

        core = mocker.Mock()

        chats = mocker.Mock()

        shutdown = await app._connect_discord(core, chats, mocker.Mock())

        discord_bot.assert_called_once_with('123', core, chats)
        discord_bot.return_value.register_commands.assert_called_once_with()
        discord_bot.return_value.start.assert_awaited_once_with('token')
        assert shutdown == discord_bot.return_value.stop
        core.roles.register.assert_called_once_with(
            Platform.DISCORD, discord_bot.return_value.standing
        )
        core.group_names.register.assert_called_once_with(
            Platform.DISCORD, discord_bot.return_value.group_name
        )
        chats.register.assert_called_once_with(
            Platform.DISCORD, discord_bot.return_value.channels, discord_bot.return_value.leave
        )


class TestLifespan:
    @pytest.fixture(autouse=True)
    def startup(self, mocker, tmp_path):
        core = mocker.patch.object(app, 'register_all_commands').return_value
        # Never the database in .env: the switches are read at startup.
        core.config.switches = mocker.create_autospec(BotSwitches, instance=True)
        mocker.patch.object(app.settings, 'media_spool_dir', str(tmp_path))
        mocker.patch.object(app.SchemaMigrator, 'upgrade')
        mocker.patch.object(app.Database, 'engine')
        # Never the database in .env: the sweep deletes from it at startup.
        store = mocker.patch.object(app, 'SqlCurationStore')
        store.return_value.expire = mocker.AsyncMock()
        mocker.patch.object(app.MongoDBConnection, 'close')
        mocker.patch.object(app.Database, 'close')
        mocker.patch.object(app.settings, 'discord_token', '')
        mocker.patch.object(app.settings, 'telegram_token', '')
        mocker.patch.object(app.settings, 'rabbitmq_url', '')
        mocker.patch.object(app.settings, 'media_base_url', '')
        # Never the Redis in .env: the usage copy reads it at startup.
        mocker.patch.object(app.settings, 'redis_url', '')

    @pytest.mark.anyio
    async def test_migrates_the_schema_before_any_platform_starts(self, mocker):
        mocker.patch.object(app.settings, 'rabbitmq_url', 'amqp://broker')
        steps: list[str] = []
        upgrade = mocker.patch.object(
            app.SchemaMigrator, 'upgrade', side_effect=lambda _engine: steps.append('migrate')
        )
        connected = asyncio.Event()

        async def connect(_core, _people, _chats, _announcements, _media_links):
            steps.append('whatsapp')
            connected.set()
            return mocker.AsyncMock()

        mocker.patch.object(app, '_connect_whatsapp', connect)

        async with app.lifespan(FastAPI()):
            await connected.wait()

        assert steps == ['migrate', 'whatsapp']
        upgrade.assert_awaited_once_with(app.Database.engine.return_value)

    @pytest.mark.anyio
    async def test_starts_when_telegram_rejects_the_token(self, mocker):
        mocker.patch.object(app.settings, 'telegram_token', 'revoked-token')
        rejected = asyncio.Event()

        async def reject_token():
            rejected.set()
            raise PlatformAuthenticationError(Platform.TELEGRAM)

        telegram_bot = mocker.patch.object(app, 'TelegramBot')
        telegram_bot.return_value.start = reject_token
        fastapi_app = FastAPI()

        async with app.lifespan(fastapi_app):
            await rejected.wait()

            assert fastapi_app.state.platforms.statuses() == {
                Platform.TELEGRAM: PlatformStatus.FAILED
            }

    @pytest.mark.anyio
    async def test_connects_whatsapp_when_rabbitmq_url_is_set(self, mocker):
        mocker.patch.object(app.settings, 'rabbitmq_url', 'amqp://broker')
        connected = asyncio.Event()
        received: list = []

        async def connect(core, people, chats, announcements, media_links):
            received.append((core, people, media_links))
            connected.set()
            return mocker.AsyncMock()

        mocker.patch.object(app, '_connect_whatsapp', connect)
        fastapi_app = FastAPI()

        async with app.lifespan(fastapi_app):
            await connected.wait()

            assert fastapi_app.state.platforms.statuses() == {Platform.WHATSAPP: PlatformStatus.UP}
        core = app.register_all_commands.return_value
        assert received == [(core, fastapi_app.state.people, None)]

    @pytest.mark.anyio
    async def test_serves_media_links_once_configured(self, mocker):
        mocker.patch.object(app.settings, 'media_base_url', 'http://10.0.0.2:8000')
        mocker.patch.object(app.settings, 'media_url_secret', 's' * 32)
        fastapi_app = FastAPI()

        async with app.lifespan(fastapi_app):
            assert fastapi_app.state.media_links.base_url == 'http://10.0.0.2:8000'

    @pytest.mark.anyio
    async def test_reads_the_switches_before_any_platform_starts(self, mocker):
        mocker.patch.object(app.settings, 'telegram_token', 'token')
        switches = app.register_all_commands.return_value.config.switches
        seen = []

        def start(*_args) -> None:
            seen.append(switches.reload.await_count)

        mocker.patch.object(app.PlatformSupervisor, 'start', side_effect=start)
        running = asyncio.Event()
        switches.run.side_effect = running.set

        async with app.lifespan(FastAPI()):
            await asyncio.wait_for(running.wait(), timeout=1)

        assert seen == [1]

    @pytest.mark.anyio
    async def test_drops_old_curation_items_from_the_start(self, mocker):
        swept = asyncio.Event()

        async def expire(_before) -> None:
            swept.set()

        mocker.patch.object(app.SqlCurationStore.return_value, 'expire', expire)

        async with app.lifespan(FastAPI()), asyncio.timeout(5):
            await swept.wait()

    @pytest.mark.anyio
    async def test_sweeps_the_spool_without_media_links(self, mocker):
        swept = asyncio.Event()
        mocker.patch.object(app.MediaSpool, 'sweep', side_effect=swept.set)

        async with app.lifespan(FastAPI()), asyncio.timeout(5):
            await swept.wait()

    @pytest.mark.anyio
    async def test_hands_the_spool_to_the_commands_without_media_links(self, tmp_path):
        async with app.lifespan(FastAPI()):
            pass

        app.register_all_commands.assert_called_once_with(media_spool=tmp_path)

    @pytest.mark.anyio
    async def test_links_media_from_the_spool_the_commands_download_to(self, mocker, tmp_path):
        mocker.patch.object(app.settings, 'media_base_url', 'http://10.0.0.2:8000')
        mocker.patch.object(app.settings, 'media_url_secret', 's' * 32)
        fastapi_app = FastAPI()

        async with app.lifespan(fastapi_app):
            assert fastapi_app.state.media_links.spool == tmp_path

    @pytest.mark.anyio
    async def test_spools_media_in_the_private_default_directory(self, mocker, tmp_path):
        mocker.patch.object(app.settings, 'media_spool_dir', '')
        default = mocker.patch.object(app.MediaSpool, 'private_default')
        default.return_value = app.MediaSpool(tmp_path / 'default')

        async with app.lifespan(FastAPI()):
            pass

        app.register_all_commands.assert_called_once_with(media_spool=tmp_path / 'default')

    @pytest.mark.anyio
    async def test_keeps_media_inline_while_unconfigured(self):
        fastapi_app = FastAPI()

        async with app.lifespan(fastapi_app):
            assert fastapi_app.state.media_links is None

    @pytest.mark.anyio
    async def test_keeps_media_inline_when_the_secret_is_too_short(self, mocker):
        mocker.patch.object(app.settings, 'media_base_url', 'http://10.0.0.2:8000')
        mocker.patch.object(app.settings, 'media_url_secret', 'short')
        fastapi_app = FastAPI()

        with capture_logs() as logs:
            async with app.lifespan(fastapi_app):
                assert fastapi_app.state.media_links is None

        assert 'media_links_disabled' in [log['event'] for log in logs]

    @pytest.mark.anyio
    async def test_counts_usage_once_redis_is_configured(self, mocker):
        mocker.patch.object(app.Redis, 'from_url', return_value=FakeRedis())
        mocker.patch.object(app.settings, 'redis_url', 'redis://redis:6379')
        copied = asyncio.Event()
        mocker.patch.object(app.UsageCounter, 'copy', side_effect=copied.set)
        fastapi_app = FastAPI()

        async with app.lifespan(fastapi_app), asyncio.timeout(5):
            await copied.wait()

            assert fastapi_app.state.usage_report is not None
        listener = app.register_all_commands.return_value.registry.on_success
        [call] = listener.call_args_list
        assert call.args[0].__func__ is app.UsageCounter.record
        listeners = app.register_all_commands.return_value.registry.on_end.call_args_list
        moments, health = (call.args[0] for call in listeners)
        assert moments.__func__ is app.MomentLog.record
        record = mocker.patch.object(fastapi_app.state.health_log, 'record')
        health(CommandConfig(name='d20'), None, None)
        record.assert_called_once_with('d20', None)

    @pytest.mark.anyio
    async def test_counts_nothing_without_redis(self):
        fastapi_app = FastAPI()

        async with app.lifespan(fastapi_app):
            assert fastapi_app.state.usage_report is None
            assert fastapi_app.state.health_log is None

        registry = app.register_all_commands.return_value.registry
        registry.on_success.assert_not_called()
        registry.on_end.assert_not_called()

    @pytest.mark.anyio
    async def test_opens_the_panel_once_configured(self, mocker):
        mocker.patch.object(app.settings, 'redis_url', 'redis://localhost:6379')
        mocker.patch.object(app.settings, 'jwt_secret', 's' * 32)
        mocker.patch.object(app.settings, 'web_origin', 'https://panel.test')

        fastapi_app = FastAPI()
        async with app.lifespan(fastapi_app):
            assert fastapi_app.state.member_auth.origin == 'https://panel.test'

    @pytest.mark.anyio
    @pytest.mark.parametrize('missing', ['redis_url', 'jwt_secret', 'web_origin'])
    async def test_keeps_the_panel_closed_while_unconfigured(self, mocker, missing):
        configured = {
            'redis_url': 'redis://localhost:6379',
            'jwt_secret': 's' * 32,
            'web_origin': 'https://panel.test',
        }
        for name, value in {**configured, missing: ''}.items():
            mocker.patch.object(app.settings, name, value)
        fastapi_app = FastAPI()

        async with app.lifespan(fastapi_app):
            assert fastapi_app.state.member_auth is None

    @pytest.mark.anyio
    async def test_keeps_the_panel_closed_when_the_secret_is_too_short(self, mocker):
        mocker.patch.object(app.settings, 'redis_url', 'redis://localhost:6379')
        mocker.patch.object(app.settings, 'jwt_secret', 'short')
        mocker.patch.object(app.settings, 'web_origin', 'https://panel.test')
        fastapi_app = FastAPI()

        with capture_logs() as logs:
            async with app.lifespan(fastapi_app):
                assert fastapi_app.state.member_auth is None

        assert 'member_auth_disabled' in [log['event'] for log in logs]

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('missing', 'is_open'),
        [
            ({}, True),
            ({'redis_url': ''}, False),
            ({'turnstile_site_key': ''}, False),
            ({'turnstile_secret': ''}, False),
            ({'jwt_secret': 'short'}, False),
        ],
    )
    async def test_opens_the_chat_once_turnstile_is_configured(self, mocker, missing, is_open):
        configured = {
            'redis_url': 'redis://localhost:6379',
            'jwt_secret': 's' * 32,
            'web_origin': 'https://panel.test',
            'turnstile_site_key': 'site',
            'turnstile_secret': 'secret',
        }
        for name, value in {**configured, **missing}.items():
            mocker.patch.object(app.settings, name, value)
        fastapi_app = FastAPI()

        async with app.lifespan(fastapi_app):
            assert (fastapi_app.state.web_chat is not None) is is_open

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('missing', 'is_open'),
        [
            ({}, True),
            ({'redis_url': None}, True),
            ({'web_origin': ''}, False),
            ({'jwt_secret': 'short'}, False),
            ({'owner_emails': ''}, False),
            ({'cf_access_team_domain': ''}, False),
            ({'cf_access_aud': ''}, False),
        ],
    )
    async def test_opens_the_owner_side_once_access_is_configured(self, mocker, missing, is_open):
        configured = {
            'jwt_secret': 's' * 32,
            'web_origin': 'https://panel.test',
            'owner_emails': 'Owner@panel.test, second@panel.test,',
            'cf_access_team_domain': 'team.cloudflareaccess.com',
            'cf_access_aud': 'aud',
        }
        for name, value in {**configured, **missing}.items():
            mocker.patch.object(app.settings, name, value)
        fastapi_app = FastAPI()

        async with app.lifespan(fastapi_app):
            auth = fastapi_app.state.owner_auth

        assert (auth is not None) is is_open
        if auth:
            assert auth.emails == {'owner@panel.test', 'second@panel.test'}

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('missing', 'exists'),
        [
            ({}, True),
            ({'cloudflare_analytics_token': ''}, False),
            ({'cloudflare_account_id': ''}, False),
            ({'cloudflare_zone_id': ''}, False),
            ({'redis_url': ''}, False),
        ],
    )
    async def test_reports_traffic_once_cloudflare_is_configured(self, mocker, missing, exists):
        configured = {
            'cloudflare_analytics_token': 'token',
            'cloudflare_account_id': 'account',
            'cloudflare_zone_id': 'zone',
            'redis_url': 'redis://cache',
            'web_origin': 'https://site.test',
        }
        for name, value in {**configured, **missing}.items():
            mocker.patch.object(app.settings, name, value)
        fastapi_app = FastAPI()

        async with app.lifespan(fastapi_app):
            report = fastapi_app.state.traffic_report

        assert (report is not None) is exists

    @pytest.mark.anyio
    async def test_watches_the_event_loop_lag_until_shutdown(self, mocker):
        started = asyncio.Event()
        stopped = asyncio.Event()

        async def run():
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()

        mocker.patch.object(app, 'LoopLagMonitor').return_value.run = run

        async with app.lifespan(FastAPI()):
            await started.wait()

        assert stopped.is_set()

    @pytest.mark.anyio
    async def test_skips_whatsapp_when_rabbitmq_url_is_unset(self, mocker):
        connect = mocker.patch.object(app, '_connect_whatsapp')

        async with app.lifespan(FastAPI()):
            pass

        connect.assert_not_called()

    @pytest.mark.anyio
    async def test_starts_when_discord_rejects_the_token(self, mocker):
        mocker.patch.object(app.settings, 'discord_token', 'revoked-token')
        mocker.patch.object(app.settings, 'discord_server_guild_id', '123')
        rejected = asyncio.Event()

        async def reject_token(_token):
            rejected.set()
            raise PlatformAuthenticationError(Platform.DISCORD)

        discord_bot = mocker.patch.object(app, 'DiscordBot')
        discord_bot.return_value.start = reject_token
        fastapi_app = FastAPI()

        async with app.lifespan(fastapi_app):
            await rejected.wait()

            assert fastapi_app.state.platforms.statuses() == {
                Platform.DISCORD: PlatformStatus.FAILED
            }

    @pytest.mark.anyio
    async def test_closes_the_databases_when_a_platform_fails_to_stop(self, mocker):
        failure = ExceptionGroup('platform shutdown failed', [RuntimeError()])
        mocker.patch.object(app.PlatformSupervisor, 'stop', side_effect=failure)

        with pytest.raises(ExceptionGroup):
            async with app.lifespan(FastAPI()):
                pass

        app.MongoDBConnection.close.assert_awaited_once_with()
        app.Database.close.assert_awaited_once_with()
