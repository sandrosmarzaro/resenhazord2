"""Register all Python-side commands with the CommandRegistry."""

from pathlib import Path

from redis.asyncio import Redis

from bot.application.agent_response import AgentResponseTranslator
from bot.application.bot_core import BotCore
from bot.application.bot_switches import BotSwitches
from bot.application.chat_settings import ChatSettings
from bot.application.command_registry import CommandRegistry
from bot.application.config_editor import ConfigEditor
from bot.application.config_service import ConfigService
from bot.application.curation_capture import CurationCapture
from bot.application.example_selector import ExampleSelector
from bot.application.group_names import GroupNames
from bot.application.live_roles import LiveRoles
from bot.application.llm_command_mapper import LLMCommandMapper
from bot.application.member_blocks import MemberBlocks
from bot.application.togglable_commands import TogglableCommands
from bot.domain.commands.add import AddCommand
from bot.domain.commands.adm import AdmCommand
from bot.domain.commands.animal import AnimalCommand
from bot.domain.commands.announcements import AnnouncementsCommand
from bot.domain.commands.audio import AudioCommand
from bot.domain.commands.ban import BanCommand
from bot.domain.commands.beer import BeerCommand
from bot.domain.commands.bible import BibleCommand
from bot.domain.commands.birthday import BirthdayCommand
from bot.domain.commands.borges import BorgesCommand
from bot.domain.commands.bug_report import BugReportCommand
from bot.domain.commands.car import CarCommand
from bot.domain.commands.clash_royale import ClashRoyaleCommand
from bot.domain.commands.config import ConfigCommand
from bot.domain.commands.country_flag import CountryFlagCommand
from bot.domain.commands.currency import CurrencyCommand
from bot.domain.commands.d20 import D20Command
from bot.domain.commands.dev import DevCommand
from bot.domain.commands.download import DownloadCommand
from bot.domain.commands.drive import DriveCommand
from bot.domain.commands.extract import ExtractCommand
from bot.domain.commands.fact import FactCommand
from bot.domain.commands.fipe import FipeCommand
from bot.domain.commands.football_player import FootballPlayerCommand
from bot.domain.commands.football_standings import FootballStandingsCommand
from bot.domain.commands.football_team import FootballTeamCommand
from bot.domain.commands.fuck import FuckCommand
from bot.domain.commands.game import GameCommand
from bot.domain.commands.group_mentions import GroupMentionsCommand
from bot.domain.commands.group_status import GroupStatusCommand
from bot.domain.commands.hearthstone import HearthstoneCommand
from bot.domain.commands.hentai import HentaiCommand
from bot.domain.commands.horoscope import HoroscopeCommand
from bot.domain.commands.jackpot import JackpotCommand
from bot.domain.commands.league_of_legends import LeagueOfLegendsCommand
from bot.domain.commands.links import LinksCommand
from bot.domain.commands.login import LoginCommand
from bot.domain.commands.lottery import LotteryCommand
from bot.domain.commands.magic_the_gathering import MagicTheGatheringCommand
from bot.domain.commands.mateus import MateusCommand
from bot.domain.commands.meal_recipes import MealRecipesCommand
from bot.domain.commands.menu import MenuCommand
from bot.domain.commands.moon import MoonCommand
from bot.domain.commands.movie_series import MovieSeriesCommand
from bot.domain.commands.music import MusicCommand
from bot.domain.commands.my_anime_list import MyAnimeListCommand
from bot.domain.commands.oi import OiCommand
from bot.domain.commands.playing_card import PlayingCardCommand
from bot.domain.commands.pokemon import PokemonCommand
from bot.domain.commands.pokemon_tcg import PokemonTCGCommand
from bot.domain.commands.porno import PornoCommand
from bot.domain.commands.puppy import PuppyCommand
from bot.domain.commands.quran import QuranCommand
from bot.domain.commands.reels import ReelsCommand
from bot.domain.commands.rule34 import Rule34Command
from bot.domain.commands.score import ScoreCommand
from bot.domain.commands.screener import ScreenerCommand
from bot.domain.commands.short import ShortCommand
from bot.domain.commands.sticker import StickerCommand
from bot.domain.commands.torah import TorahCommand
from bot.domain.commands.yugioh import YugiohCommand
from bot.domain.services.bug_report.telemetry_links import TelemetryLinks
from bot.domain.services.discord import DiscordService
from bot.domain.services.group_admin import GroupAdminService
from bot.infrastructure.cached_config_store import CachedConfigStore
from bot.infrastructure.config_store import SqlConfigStore
from bot.infrastructure.contact_cipher import ContactCipher
from bot.infrastructure.curation_store import SqlCurationStore
from bot.infrastructure.database import Database
from bot.infrastructure.execution_store import ExecutionStore
from bot.infrastructure.github_issues import GitHubIssues
from bot.infrastructure.issue_filings import IssueFilings
from bot.infrastructure.llm.agent_feedback import AgentFeedback
from bot.infrastructure.llm.agent_graph_nodes import AgentGraphNodes
from bot.infrastructure.llm.graph_orchestrator import GraphAgentOrchestrator
from bot.infrastructure.llm.langchain_provider import LangChainProvider
from bot.infrastructure.llm.langsmith_prompt_registry import LangSmithPromptRegistry
from bot.infrastructure.llm.upstash_retriever import UpstashExampleRetriever
from bot.infrastructure.login_links import LoginLinks
from bot.infrastructure.mongodb import MongoDBConnection
from bot.infrastructure.opgg_client import OpggClient
from bot.infrastructure.subscriber_store import SqlSubscriberStore
from bot.infrastructure.switch_store import SqlSwitchStore
from bot.infrastructure.token_budget import TokenBudget, TokenBudgetPolicy
from bot.settings import Settings


def register_all_commands(
    settings: Settings | None = None, media_spool: Path | None = None
) -> BotCore:
    if settings is None:
        settings = Settings()

    MongoDBConnection.configure(settings.mongodb_uri, settings.mongodb_db_name)
    Database.configure(settings.database_url)
    executions = ExecutionStore(_redis(settings))
    config_store = CachedConfigStore(SqlConfigStore())
    registry = CommandRegistry()
    _register_simple_commands(registry)
    _register_configured_commands(registry, settings, media_spool)
    commands = TogglableCommands(registry)
    registry.register(_config_command(config_store, commands))
    registry.register(_bug_report_command(settings, executions))
    admin = GroupAdminService(config_store)
    if (redis := _redis(settings)) and settings.panel_ready:
        registry.register(LoginCommand(admin, LoginLinks(redis), settings.web_origin))

    # After commands are registered, so the mapper sees the full tool set.
    agent = build_agent_graph(
        registry, settings, settings.redis_url, capture=_curation_capture(settings)
    )
    return BotCore(
        agent,
        executions,
        ConfigService(config_store, BotSwitches(SqlSwitchStore(), _redis(settings))),
        registry,
        LiveRoles(admin),
        ChatSettings(config_store, commands),
        GroupNames(),
    )


def build_agent_graph(
    registry: CommandRegistry,
    settings: Settings,
    redis_url: str | None,
    capture: CurationCapture | None = None,
) -> GraphAgentOrchestrator:
    # redis_url present -> durable Redis checkpointer; absent -> in-memory MemorySaver.
    provider = LangChainProvider.from_credentials(
        settings.groq_api_key, settings.google_ai_studio_token
    )
    prompt_registry = None
    if settings.langsmith_api_key:
        prompt_registry = LangSmithPromptRegistry.from_credentials(
            settings.langsmith_api_key,
            settings.langsmith_prompt_name,
            settings.langsmith_prompt_tag,
        )
    budget = TokenBudget.from_url(redis_url, _budget_policy(settings)) if redis_url else None
    nodes = AgentGraphNodes(
        ExampleSelector(example_index(settings)),
        LLMCommandMapper(registry, provider, prompt_registry, budget),
        AgentResponseTranslator(registry),
        AgentFeedback(registry, capture),
    )
    return GraphAgentOrchestrator(nodes, redis_url)


def example_index(settings: Settings) -> UpstashExampleRetriever | None:
    if not settings.upstash_vector_rest_url:
        return None
    return UpstashExampleRetriever.from_credentials(
        settings.upstash_vector_rest_url, settings.upstash_vector_rest_token
    )


def subscriber_store(settings: Settings) -> SqlSubscriberStore | None:
    cipher = ContactCipher.from_keys(settings.contact_encryption_key, settings.contact_hash_key)
    return SqlSubscriberStore(cipher) if cipher else None


def _curation_capture(settings: Settings) -> CurationCapture | None:
    # Only the owner's screen reads what it keeps.
    if not settings.owner_ready:
        return None
    return CurationCapture(SqlCurationStore(), settings.jwt_secret.encode())


def _budget_policy(settings: Settings) -> TokenBudgetPolicy:
    owners = frozenset(jid.strip() for jid in settings.owner_jids.split(',') if jid.strip())
    return TokenBudgetPolicy(
        settings.agent_tokens_per_day_user,
        settings.agent_tokens_per_day_group,
        enforce=settings.agent_budget_enforce,
        owners=owners,
    )


def _register_simple_commands(registry: CommandRegistry) -> None:
    registry.register(AdmCommand())
    registry.register(QuranCommand())
    registry.register(AnimalCommand())
    registry.register(AudioCommand())
    registry.register(PlayingCardCommand())
    registry.register(LotteryCommand())
    registry.register(BirthdayCommand())
    registry.register(BorgesCommand())
    registry.register(CarCommand())
    registry.register(ClashRoyaleCommand())
    registry.register(CurrencyCommand())
    registry.register(D20Command())
    registry.register(DevCommand())
    registry.register(ExtractCommand())
    registry.register(FactCommand())
    registry.register(FipeCommand())
    registry.register(FootballPlayerCommand())
    registry.register(FootballStandingsCommand())
    registry.register(FootballTeamCommand())
    registry.register(GroupMentionsCommand())
    registry.register(GroupStatusCommand())
    registry.register(HoroscopeCommand())
    registry.register(JackpotCommand())
    registry.register(MoonCommand())
    registry.register(MagicTheGatheringCommand())
    registry.register(MateusCommand())
    registry.register(MealRecipesCommand())
    registry.register(MenuCommand(registry))
    registry.register(MyAnimeListCommand())
    registry.register(OiCommand())
    registry.register(PokemonCommand())
    registry.register(PokemonTCGCommand())
    registry.register(ScoreCommand())
    registry.register(ScreenerCommand())
    registry.register(PuppyCommand())
    registry.register(Rule34Command())
    registry.register(TorahCommand())
    registry.register(YugiohCommand())


def _register_configured_commands(
    registry: CommandRegistry, settings: Settings, media_spool: Path | None
) -> None:
    registry.register(AddCommand(bot_jid=settings.resenhazord2_jid))
    registry.register(AnnouncementsCommand(subscriber_store(settings)))
    registry.register(BanCommand(bot_jid=settings.resenhazord2_jid))
    registry.register(BibleCommand())
    registry.register(LeagueOfLegendsCommand(OpggClient(settings.opgg_mcp_url)))
    registry.register(
        LinksCommand(
            settings.resenhazord2_jid, settings.discord_app_id, settings.telegram_bot_username
        )
    )
    registry.register(CountryFlagCommand(api_key=settings.restcountries_api_key))
    # Set while media links are on: WhatsApp replies then carry downloads by reference.
    registry.register(DownloadCommand(settings.ytdlp_cookies, spool=media_spool))
    registry.register(ReelsCommand(settings.ytdlp_cookies, spool=media_spool))
    registry.register(ShortCommand(settings.ytdlp_cookies, spool=media_spool))
    registry.register(PornoCommand(spool=media_spool))
    registry.register(FuckCommand(spool=media_spool))
    registry.register(StickerCommand(cookies_path=settings.ytdlp_cookies))
    registry.register(
        DriveCommand(
            discord=DiscordService(settings.discord_token, settings.discord_drive_guild_id)
            if settings.discord_token and settings.discord_drive_guild_id
            else None
        )
    )
    registry.register(
        MovieSeriesCommand(tmdb_api_key=settings.tmdb_api_key, omdb_api_key=settings.omdb_api_key)
    )
    registry.register(
        GameCommand(
            twitch_client_id=settings.twitch_client_id,
            twitch_client_secret=settings.twitch_client_secret,
            rawg_api_key=settings.rawg_api_key,
        )
    )
    registry.register(
        HearthstoneCommand(bnet_id=settings.bnet_id, bnet_secret=settings.bnet_secret)
    )
    registry.register(HentaiCommand())
    registry.register(MusicCommand(jamendo_client_id=settings.jamendo_client_id))
    registry.register(BeerCommand(off_session=settings.off_session))


def _config_command(store: CachedConfigStore, commands: TogglableCommands) -> ConfigCommand:
    return ConfigCommand(
        GroupAdminService(store), ConfigEditor(store, commands), MemberBlocks(store)
    )


def _bug_report_command(settings: Settings, executions: ExecutionStore) -> BugReportCommand:
    issues = None
    if settings.github_issues_token:
        issues = GitHubIssues(settings.github_issues_token, settings.github_repository)
    links = TelemetryLinks(settings.grafana_url, settings.sentry_org)
    return BugReportCommand(issues, IssueFilings(_redis(settings)), links, executions)


def _redis(settings: Settings) -> Redis | None:
    return Redis.from_url(settings.redis_url) if settings.redis_url else None
