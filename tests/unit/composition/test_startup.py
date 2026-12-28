import asyncio

import pytest
from fakeredis.aioredis import FakeRedis
from fastapi import FastAPI
from redis.asyncio import Redis
from structlog.testing import capture_logs

from bot.application.commands.bot_switches import BotSwitches
from bot.application.usage.moment_log import MomentLog
from bot.application.usage.usage_counter import UsageCounter
from bot.composition import discord, startup, telegram
from bot.domain.commands.fun.oi import OiCommand
from bot.domain.models.command.config import CommandConfig, Platform
from bot.infrastructure.database.database import Database
from bot.infrastructure.database.schema_migrator import SchemaMigrator
from bot.infrastructure.mongo.mongodb import MongoDBConnection
from bot.infrastructure.outside.media_spool import MediaSpool
from bot.infrastructure.platform.platform_supervisor import (
    PlatformAuthenticationError,
    PlatformStatus,
    PlatformSupervisor,
)


@pytest.fixture
def anyio_backend():
    return 'asyncio'


class TestLifespan:
    @pytest.fixture(autouse=True)
    def database(self, settings, mocker, tmp_path):
        core = mocker.patch.object(startup, 'register_all_commands').return_value
        core.config.switches = mocker.create_autospec(BotSwitches, instance=True)
        mocker.patch.object(settings, 'media_spool_dir', str(tmp_path))
        mocker.patch.object(SchemaMigrator, 'upgrade')
        mocker.patch.object(Database, 'engine')
        store = mocker.patch.object(startup, 'SqlCurationInbox')
        store.return_value.expire = mocker.AsyncMock()
        mocker.patch.object(MongoDBConnection, 'close')
        mocker.patch.object(Database, 'close')

    @pytest.mark.anyio
    async def test_migrates_the_schema_before_any_platform_starts(self, settings, mocker):
        mocker.patch.object(settings, 'rabbitmq_url', 'amqp://broker')
        steps: list[str] = []
        upgrade = mocker.patch.object(
            SchemaMigrator, 'upgrade', side_effect=lambda _engine: steps.append('migrate')
        )
        connected = asyncio.Event()

        async def connect(_settings, _runtime):
            steps.append('whatsapp')
            connected.set()
            return mocker.AsyncMock()

        mocker.patch.object(startup, 'connect_whatsapp', connect)

        async with startup.lifespan(settings, FastAPI()):
            await connected.wait()

        assert steps == ['migrate', 'whatsapp']
        upgrade.assert_awaited_once_with(Database.engine.return_value)

    @pytest.mark.anyio
    async def test_starts_when_telegram_rejects_the_token(self, settings, mocker):
        mocker.patch.object(settings, 'telegram_token', 'revoked-token')
        rejected = asyncio.Event()

        async def reject_token():
            rejected.set()
            raise PlatformAuthenticationError(Platform.TELEGRAM)

        telegram_bot = mocker.patch.object(telegram, 'TelegramBot')
        telegram_bot.return_value.start = reject_token
        fastapi_app = FastAPI()

        async with startup.lifespan(settings, fastapi_app):
            await rejected.wait()

            assert fastapi_app.state.platforms.statuses() == {
                Platform.TELEGRAM: PlatformStatus.FAILED
            }

    @pytest.mark.anyio
    async def test_connects_whatsapp_when_rabbitmq_url_is_set(self, settings, mocker):
        mocker.patch.object(settings, 'rabbitmq_url', 'amqp://broker')
        connected = asyncio.Event()
        received: list = []

        async def connect(_settings, runtime):
            received.append((runtime.core, runtime.people, runtime.media_links))
            connected.set()
            return mocker.AsyncMock()

        mocker.patch.object(startup, 'connect_whatsapp', connect)
        fastapi_app = FastAPI()

        async with startup.lifespan(settings, fastapi_app):
            await connected.wait()

            assert fastapi_app.state.platforms.statuses() == {Platform.WHATSAPP: PlatformStatus.UP}
        core = startup.register_all_commands.return_value
        assert received == [(core, fastapi_app.state.people, None)]

    @pytest.mark.anyio
    async def test_serves_media_links_once_configured(self, settings, mocker):
        mocker.patch.object(settings, 'media_base_url', 'http://10.0.0.2:8000')
        mocker.patch.object(settings, 'media_url_secret', 's' * 32)
        fastapi_app = FastAPI()

        async with startup.lifespan(settings, fastapi_app):
            assert fastapi_app.state.media_links.base_url == 'http://10.0.0.2:8000'

    @pytest.mark.anyio
    async def test_reads_the_switches_before_any_platform_starts(self, settings, mocker):
        mocker.patch.object(settings, 'telegram_token', 'token')
        switches = startup.register_all_commands.return_value.config.switches
        seen = []

        def start(*_args) -> None:
            seen.append(switches.reload.await_count)

        mocker.patch.object(PlatformSupervisor, 'start', side_effect=start)
        running = asyncio.Event()
        switches.run.side_effect = running.set

        async with startup.lifespan(settings, FastAPI()):
            await asyncio.wait_for(running.wait(), timeout=1)

        assert seen == [1]

    @pytest.mark.anyio
    async def test_drops_old_curation_items_from_the_start(self, settings, mocker):
        swept = asyncio.Event()

        async def expire(_before) -> None:
            swept.set()

        mocker.patch.object(startup.SqlCurationInbox.return_value, 'expire', expire)

        async with startup.lifespan(settings, FastAPI()), asyncio.timeout(5):
            await swept.wait()

    @pytest.mark.anyio
    async def test_sweeps_the_spool_without_media_links(self, settings, mocker):
        swept = asyncio.Event()
        mocker.patch.object(MediaSpool, 'sweep', side_effect=swept.set)

        async with startup.lifespan(settings, FastAPI()), asyncio.timeout(5):
            await swept.wait()

    @pytest.mark.anyio
    async def test_hands_the_spool_to_the_commands_without_media_links(self, settings, tmp_path):
        async with startup.lifespan(settings, FastAPI()):
            pass

        startup.register_all_commands.assert_called_once_with(settings, tmp_path)

    @pytest.mark.anyio
    async def test_links_media_from_the_spool_the_commands_download_to(
        self, settings, mocker, tmp_path
    ):
        mocker.patch.object(settings, 'media_base_url', 'http://10.0.0.2:8000')
        mocker.patch.object(settings, 'media_url_secret', 's' * 32)
        fastapi_app = FastAPI()

        async with startup.lifespan(settings, fastapi_app):
            assert fastapi_app.state.media_links.spool == tmp_path

    @pytest.mark.anyio
    async def test_spools_media_in_the_private_default_directory(self, settings, mocker, tmp_path):
        mocker.patch.object(settings, 'media_spool_dir', '')
        default = mocker.patch.object(MediaSpool, 'private_default')
        default.return_value = MediaSpool(tmp_path / 'default')

        async with startup.lifespan(settings, FastAPI()):
            pass

        startup.register_all_commands.assert_called_once_with(settings, tmp_path / 'default')

    @pytest.mark.anyio
    async def test_keeps_media_inline_while_unconfigured(self, settings):
        fastapi_app = FastAPI()

        async with startup.lifespan(settings, fastapi_app):
            assert fastapi_app.state.media_links is None

    @pytest.mark.anyio
    async def test_keeps_media_inline_when_the_secret_is_too_short(self, settings, mocker):
        mocker.patch.object(settings, 'media_base_url', 'http://10.0.0.2:8000')
        mocker.patch.object(settings, 'media_url_secret', 'short')
        fastapi_app = FastAPI()

        with capture_logs() as logs:
            async with startup.lifespan(settings, fastapi_app):
                assert fastapi_app.state.media_links is None

        assert 'media_links_disabled' in [log['event'] for log in logs]

    @pytest.mark.anyio
    async def test_counts_usage_once_redis_is_configured(self, settings, mocker):
        mocker.patch.object(Redis, 'from_url', return_value=FakeRedis())
        mocker.patch.object(settings, 'redis_url', 'redis://redis:6379')
        copied = asyncio.Event()
        mocker.patch.object(UsageCounter, 'copy', side_effect=copied.set)
        command = OiCommand()
        registry = startup.register_all_commands.return_value.registry
        mocker.patch.object(registry, 'commands', [command])
        fastapi_app = FastAPI()

        async with startup.lifespan(settings, fastapi_app), asyncio.timeout(5):
            await copied.wait()

            assert fastapi_app.state.usage_report is not None
        assert command.on_success.__func__ is UsageCounter.record
        moments, health = command.on_end
        assert moments.__func__ is MomentLog.record
        record = mocker.patch.object(fastapi_app.state.health_log, 'record')
        health(CommandConfig(name='d20'), None, None)
        record.assert_called_once_with('d20', None)

    @pytest.mark.anyio
    async def test_counts_nothing_without_redis(self, settings, mocker):
        command = OiCommand()
        registry = startup.register_all_commands.return_value.registry
        mocker.patch.object(registry, 'commands', [command])
        fastapi_app = FastAPI()

        async with startup.lifespan(settings, fastapi_app):
            assert fastapi_app.state.usage_report is None
            assert fastapi_app.state.health_log is None

        assert (command.on_success, command.on_end) == (None, [])

    @pytest.mark.anyio
    async def test_opens_the_panel_once_configured(self, settings, mocker):
        mocker.patch.object(settings, 'redis_url', 'redis://localhost:6379')
        mocker.patch.object(settings, 'jwt_secret', 's' * 32)
        mocker.patch.object(settings, 'web_origin', 'https://panel.test')

        fastapi_app = FastAPI()
        async with startup.lifespan(settings, fastapi_app):
            assert fastapi_app.state.member_auth.origin == 'https://panel.test'

    @pytest.mark.anyio
    @pytest.mark.parametrize('missing', ['redis_url', 'jwt_secret', 'web_origin'])
    async def test_keeps_the_panel_closed_while_unconfigured(self, settings, mocker, missing):
        configured = {
            'redis_url': 'redis://localhost:6379',
            'jwt_secret': 's' * 32,
            'web_origin': 'https://panel.test',
        }
        for name, value in {**configured, missing: ''}.items():
            mocker.patch.object(settings, name, value)
        fastapi_app = FastAPI()

        async with startup.lifespan(settings, fastapi_app):
            assert fastapi_app.state.member_auth is None

    @pytest.mark.anyio
    async def test_keeps_the_panel_closed_when_the_secret_is_too_short(self, settings, mocker):
        mocker.patch.object(settings, 'redis_url', 'redis://localhost:6379')
        mocker.patch.object(settings, 'jwt_secret', 'short')
        mocker.patch.object(settings, 'web_origin', 'https://panel.test')
        fastapi_app = FastAPI()

        with capture_logs() as logs:
            async with startup.lifespan(settings, fastapi_app):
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
    async def test_opens_the_chat_once_turnstile_is_configured(
        self, settings, mocker, missing, is_open
    ):
        configured = {
            'redis_url': 'redis://localhost:6379',
            'jwt_secret': 's' * 32,
            'web_origin': 'https://panel.test',
            'turnstile_site_key': 'site',
            'turnstile_secret': 'secret',
        }
        for name, value in {**configured, **missing}.items():
            mocker.patch.object(settings, name, value)
        fastapi_app = FastAPI()

        async with startup.lifespan(settings, fastapi_app):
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
    async def test_opens_the_owner_side_once_access_is_configured(
        self, settings, mocker, missing, is_open
    ):
        configured = {
            'jwt_secret': 's' * 32,
            'web_origin': 'https://panel.test',
            'owner_emails': 'Owner@panel.test, second@panel.test,',
            'cf_access_team_domain': 'team.cloudflareaccess.com',
            'cf_access_aud': 'aud',
        }
        for name, value in {**configured, **missing}.items():
            mocker.patch.object(settings, name, value)
        fastapi_app = FastAPI()

        async with startup.lifespan(settings, fastapi_app):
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
    async def test_reports_traffic_once_cloudflare_is_configured(
        self, settings, mocker, missing, exists
    ):
        configured = {
            'cloudflare_analytics_token': 'token',
            'cloudflare_account_id': 'account',
            'cloudflare_zone_id': 'zone',
            'redis_url': 'redis://cache',
            'web_origin': 'https://site.test',
        }
        for name, value in {**configured, **missing}.items():
            mocker.patch.object(settings, name, value)
        fastapi_app = FastAPI()

        async with startup.lifespan(settings, fastapi_app):
            report = fastapi_app.state.traffic_report

        assert (report is not None) is exists

    @pytest.mark.anyio
    async def test_watches_the_event_loop_lag_until_shutdown(self, settings, mocker):
        started = asyncio.Event()
        stopped = asyncio.Event()

        async def run():
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()

        mocker.patch.object(startup, 'LoopLagMonitor').return_value.run = run

        async with startup.lifespan(settings, FastAPI()):
            await started.wait()

        assert stopped.is_set()

    @pytest.mark.anyio
    async def test_skips_whatsapp_when_rabbitmq_url_is_unset(self, settings, mocker):
        connect = mocker.patch.object(startup, 'connect_whatsapp')

        async with startup.lifespan(settings, FastAPI()):
            pass

        connect.assert_not_called()

    @pytest.mark.anyio
    async def test_starts_when_discord_rejects_the_token(self, settings, mocker):
        mocker.patch.object(settings, 'discord_token', 'revoked-token')
        mocker.patch.object(settings, 'discord_server_guild_id', '123')
        rejected = asyncio.Event()

        async def reject_token(_token):
            rejected.set()
            raise PlatformAuthenticationError(Platform.DISCORD)

        discord_bot = mocker.patch.object(discord, 'DiscordBot')
        discord_bot.return_value.start = reject_token
        fastapi_app = FastAPI()

        async with startup.lifespan(settings, fastapi_app):
            await rejected.wait()

            assert fastapi_app.state.platforms.statuses() == {
                Platform.DISCORD: PlatformStatus.FAILED
            }

    @pytest.mark.anyio
    async def test_closes_the_databases_when_a_platform_fails_to_stop(self, settings, mocker):
        failure = ExceptionGroup('platform shutdown failed', [RuntimeError()])
        mocker.patch.object(PlatformSupervisor, 'stop', side_effect=failure)

        with pytest.raises(ExceptionGroup):
            async with startup.lifespan(settings, FastAPI()):
                pass

        MongoDBConnection.close.assert_awaited_once_with()
        Database.close.assert_awaited_once_with()

    @pytest.mark.anyio
    async def test_closes_the_databases_when_the_app_fails(self, settings):
        async def fail_while_running():
            async with startup.lifespan(settings, FastAPI()):
                raise RuntimeError

        with pytest.raises(RuntimeError):
            await fail_while_running()

        MongoDBConnection.close.assert_awaited_once_with()
        Database.close.assert_awaited_once_with()
