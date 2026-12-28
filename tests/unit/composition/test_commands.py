from pathlib import Path

import pytest

from bot.composition import agent, commands
from bot.composition.agent import build_agent_graph
from bot.composition.commands import register_all_commands
from bot.data.adult.redgifs_media import RedGifsMedia
from bot.data.media.whatsapp_media import WHATSAPP_VIDEO_MAX_BYTES
from bot.domain.commands.bot.bug_report import BugReportCommand
from bot.domain.models.command.config import Platform
from bot.domain.models.media.download_target import DownloadTarget
from bot.domain.services.adult.redgifs import RedGifs
from bot.domain.shared.command_registry import CommandRegistry
from bot.infrastructure.agent.token_budget import TokenBudgetPolicy
from bot.infrastructure.llm.graph_orchestrator import GraphAgentOrchestrator
from bot.settings import Settings
from tests.factories.command_data import GroupCommandDataFactory


@pytest.fixture
def factories(mocker):
    return {
        name: mocker.patch.object(getattr(agent, name), 'from_credentials')
        for name in ('LangChainProvider', 'UpstashExampleRetriever', 'LangSmithPromptRegistry')
    }


class TestAgentWiring:
    def test_returns_the_graph_orchestrator(self, monkeypatch: pytest.MonkeyPatch, factories):
        monkeypatch.setenv('REDIS_URL', '')

        core = register_all_commands(Settings())

        assert isinstance(core.agent, GraphAgentOrchestrator)

    def test_builds_the_llm_provider_from_the_keys(
        self, monkeypatch: pytest.MonkeyPatch, factories
    ):
        monkeypatch.setenv('GROQ_API_KEY', 'groq')
        monkeypatch.setenv('GOOGLE_AI_STUDIO_TOKEN', 'google')

        register_all_commands(Settings())

        factories['LangChainProvider'].assert_called_once_with('groq', 'google')

    def test_optional_services_stay_off_without_credentials(
        self, monkeypatch: pytest.MonkeyPatch, factories
    ):
        monkeypatch.setenv('UPSTASH_VECTOR_REST_URL', '')
        monkeypatch.setenv('LANGSMITH_API_KEY', '')

        register_all_commands(Settings())

        factories['UpstashExampleRetriever'].assert_not_called()
        factories['LangSmithPromptRegistry'].assert_not_called()

    def test_credentials_build_optional_services(self, monkeypatch: pytest.MonkeyPatch, factories):
        monkeypatch.setenv('UPSTASH_VECTOR_REST_URL', 'https://example.upstash.io')
        monkeypatch.setenv('UPSTASH_VECTOR_REST_TOKEN', 'token')
        monkeypatch.setenv('LANGSMITH_API_KEY', 'ls-key')
        monkeypatch.setenv('LANGSMITH_PROMPT_NAME', 'resenhazord-agent')
        monkeypatch.setenv('LANGSMITH_PROMPT_TAG', 'prod')

        register_all_commands(Settings())

        factories['UpstashExampleRetriever'].assert_called_once_with(
            'https://example.upstash.io', 'token'
        )
        factories['LangSmithPromptRegistry'].assert_called_once_with(
            'ls-key', 'resenhazord-agent', 'prod'
        )


class TestTokenBudgetWiring:
    def test_redis_builds_the_budget_from_the_settings(
        self, monkeypatch: pytest.MonkeyPatch, factories, mocker
    ):
        mocker.patch.object(agent, 'GraphAgentOrchestrator')
        from_url = mocker.patch.object(agent.TokenBudget, 'from_url')
        monkeypatch.setenv('AGENT_TOKENS_PER_DAY_USER', '1000')
        monkeypatch.setenv('AGENT_TOKENS_PER_DAY_GROUP', '5000')
        monkeypatch.setenv('AGENT_BUDGET_ENFORCE', 'true')
        monkeypatch.setenv('OWNER_JIDS', 'owner@s.whatsapp.net, owner@lid')

        build_agent_graph(CommandRegistry(), Settings(), 'redis://localhost')

        policy = TokenBudgetPolicy(
            1000, 5000, enforce=True, owners=frozenset({'owner@s.whatsapp.net', 'owner@lid'})
        )
        from_url.assert_called_once_with('redis://localhost', policy)

    def test_no_redis_means_no_budget(self, factories, mocker):
        mocker.patch.object(agent, 'GraphAgentOrchestrator')
        from_url = mocker.patch.object(agent.TokenBudget, 'from_url')

        build_agent_graph(CommandRegistry(), Settings(), None)

        from_url.assert_not_called()


class TestBugReportWiring:
    @staticmethod
    async def _bug_reply(monkeypatch, token: str, redis_url: str) -> str:
        monkeypatch.setenv('GITHUB_ISSUES_TOKEN', token)
        monkeypatch.setenv('REDIS_URL', redis_url)
        registry = register_all_commands(Settings()).registry
        command = registry.get_by_name('bug')
        data = GroupCommandDataFactory.build(text=',bug', platform=Platform.WHATSAPP)
        [message] = await command.run(data)
        return message.content.text

    @pytest.mark.anyio
    async def test_without_a_token_bug_is_not_configured(self, monkeypatch, factories):
        reply = await self._bug_reply(monkeypatch, '', '')

        assert reply == BugReportCommand.NOT_CONFIGURED

    @pytest.mark.anyio
    async def test_a_runner_github_token_alone_leaves_bug_off(self, monkeypatch, factories):
        monkeypatch.setenv('GITHUB_TOKEN', 'runner-token')

        reply = await self._bug_reply(monkeypatch, '', '')

        assert reply == BugReportCommand.NOT_CONFIGURED

    @pytest.mark.anyio
    async def test_with_a_token_bug_is_ready(self, monkeypatch, factories):
        reply = await self._bug_reply(monkeypatch, 'test-token', 'redis://127.0.0.1:1')

        assert reply == BugReportCommand.USAGE


class TestMediaSpoolWiring:
    @pytest.mark.anyio
    async def test_download_commands_take_the_platform_cap_with_a_spool(
        self, factories, mock_ytdlp, tmp_path
    ):
        registry = register_all_commands(Settings(), media_spool=tmp_path).registry
        command = registry.get_by_name('dl')
        data = GroupCommandDataFactory.build(
            text=',dl https://x.com/i/status/1', reply_media_max_bytes=WHATSAPP_VIDEO_MAX_BYTES
        )
        yt_dlp = mock_ytdlp(calls=[(b'Title\n', b'', 0), (b'video-data', b'', 0)])

        await command.run(data)

        video_args = yt_dlp.call_args_list[1][0]
        assert video_args[video_args.index('--max-filesize') + 1] == '100M'

    @pytest.mark.parametrize(('name', 'text'), [('porno', ',porno pes'), ('fuck', ',fuck @1')])
    @pytest.mark.anyio
    async def test_redgifs_videos_land_in_the_spool(self, factories, mocker, tmp_path, name, text):
        registry = register_all_commands(Settings(), media_spool=tmp_path).registry
        command = registry.get_by_name(name)
        media = RedGifsMedia(url='https://media.redgifs.com/Clip-mobile.mp4', is_video=True)
        mocker.patch.object(RedGifs, 'random_media', return_value=media)
        download = mocker.patch.object(RedGifs, 'download', return_value=tmp_path / 'video')
        data = GroupCommandDataFactory.build(
            text=text, reply_media_max_bytes=WHATSAPP_VIDEO_MAX_BYTES
        )

        await command.run(data)

        target = DownloadTarget(WHATSAPP_VIDEO_MAX_BYTES, tmp_path)
        download.assert_called_once_with(media.url, target)


class TestDiscovery:
    def test_every_command_file_is_registered(self, factories):
        settings = Settings(
            redis_url='redis://127.0.0.1:1', web_origin='https://panel.test', jwt_secret='s' * 32
        )

        registry = register_all_commands(settings).registry

        files = {path.stem for path in Path('bot/domain/commands').rglob('*.py')}
        modules = {type(command).__module__.rpartition('.')[2] for command in registry.commands}
        assert files - modules == {'base', 'card_booster'}

    @pytest.mark.parametrize(
        ('text', 'name'),
        [
            (',player', 'jogador'),
            (',team full', 'time'),
            (',announcements off', 'avisos'),
            (',audio good morning', 'áudio'),
        ],
    )
    def test_answers_to_the_english_names(self, factories, text, name):
        registry = register_all_commands(Settings()).registry

        command = registry.get_strategy(text)

        assert command.config.name == name


class TestLoginWiring:
    @pytest.fixture
    def login(self, factories):
        def _login(**overrides):
            panel = {
                'redis_url': 'redis://127.0.0.1:1',
                'jwt_secret': 's' * 32,
                'web_origin': 'https://panel.test',
            }
            settings = Settings(**{**panel, **overrides})
            return register_all_commands(settings).registry.get_by_name('login')

        return _login

    def test_login_exists_once_the_panel_is_configured(self, login):
        assert login() is not None

    @pytest.mark.parametrize(
        'missing', [{'redis_url': None}, {'web_origin': ''}, {'jwt_secret': 'short'}]
    )
    def test_there_is_no_login_without_a_panel_to_open(self, login, missing):
        assert login(**missing) is None


class TestCurationWiring:
    @pytest.mark.parametrize(('emails', 'captures'), [('owner@panel.test', True), ('', False)])
    def test_captures_only_when_an_owner_can_read_it(self, factories, mocker, emails, captures):
        build = mocker.patch.object(commands, 'build_agent_graph')
        settings = Settings(
            redis_url='',
            jwt_secret='s' * 32,
            web_origin='https://panel.test',
            owner_emails=emails,
            cf_access_team_domain='access.test',
            cf_access_aud='aud',
        )

        register_all_commands(settings)

        assert (build.call_args.kwargs['capture'] is not None) is captures
