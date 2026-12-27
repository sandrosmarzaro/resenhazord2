"""Application settings loaded from environment variables."""

from typing import ClassVar

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Sentry
    sentry_dsn: str | None = None

    # OpenTelemetry -> Grafana Cloud (LGTM). Empty endpoint disables all export
    # (init_otel is a no-op), the way sentry_dsn gates Sentry. Read through here
    # rather than the SDK's implicit env lookup so it behaves the same under
    # docker env_file and a local .env (pydantic loads .env into Settings, not
    # os.environ).
    otel_exporter_otlp_endpoint: str = ''
    otel_exporter_otlp_headers: str = ''
    otel_service_name: str = 'bot'

    # MongoDB
    mongodb_uri: str = 'mongodb://localhost:27017/resenhazord2'
    mongodb_db_name: str = 'resenhazord2'

    # Postgres — per-group command config (core node only).
    # Injected from the environment (.env locally, compose in prod); empty until
    # set, so no connection string or credential lives in the source.
    database_url: str = ''

    # Redis
    redis_url: str | None = None

    # RabbitMQ
    rabbitmq_url: str = ''

    # Server
    host: str = '0.0.0.0'
    port: int = 8000
    debug: bool = False

    resenhazord2_jid: str = ''
    resenhazord2_lid: str = ''
    resenha_jid: str = ''
    discord_token: str = ''
    discord_server_guild_id: str = ''
    discord_drive_guild_id: str = ''
    discord_app_id: str = ''
    telegram_token: str = ''
    telegram_bot_username: str = ''

    # Reply media by reference (#437). With both set, media over a megabyte is spooled
    # here and the gateway fetches it from MEDIA_BASE_URL (the core's private address,
    # e.g. http://10.0.0.2:8000) by a link signed with MEDIA_URL_SECRET (32+ chars).
    # Unset, media keeps riding inline in the reply, under the 24 MiB ceiling.
    media_base_url: str = ''
    media_url_secret: str = ''
    # Where reply media is downloaded, links on or off: Discord and Telegram upload from
    # it too. Empty: resenhazord-media (0700) in the system temp directory, the same on
    # every start so the sweep reclaims what a crash left. A symlink or a directory that
    # is not the bot's own and private there gets a fresh directory for that run.
    media_spool_dir: str = ''

    # Web panel (ADR 0014). JWT_SECRET (32+ chars) signs the sessions and WEB_ORIGIN is
    # the front's origin, the only one allowed to write. With either unset, or no
    # REDIS_URL, the panel's routes answer 404.
    jwt_secret: str = ''
    web_origin: str = ''
    # The owner's side of the panel, behind Cloudflare Access. It works without Redis.
    # OWNER_EMAILS is comma-separated; CF_ACCESS_TEAM_DOMAIN is team.cloudflareaccess.com.
    owner_emails: str = ''
    cf_access_team_domain: str = ''
    cf_access_aud: str = ''
    # What the owner sees of the site's traffic (ADR 0018). The token only reads analytics.
    # With any of them unset, or no REDIS_URL, /v1/ops/traffic answers 404.
    cloudflare_analytics_token: str = ''
    cloudflare_account_id: str = ''
    cloudflare_zone_id: str = ''

    # Who asked for the announcements in private (ADR 0019). The first key is a Fernet one and
    # the second has 32+ chars. With either unset, ,avisos on says it isn't available.
    # Change both together, after emptying the subscriber table: with only the second one
    # changed, the bot would go on writing to people whose ,avisos off it can no longer match.
    contact_encryption_key: str = ''
    contact_hash_key: str = ''

    # yt-dlp cookies file (Netscape format) for login-gated sources (Instagram, etc.).
    # Empty = no auth; path is in-container, mounted as a secret on the core node.
    ytdlp_cookies: str = ''

    bnet_id: str = ''
    bnet_secret: str = ''
    tmdb_api_key: str = ''
    omdb_api_key: str = ''
    jamendo_client_id: str = ''
    twitch_client_id: str = ''
    twitch_client_secret: str = ''
    rawg_api_key: str = ''
    restcountries_api_key: str = ''
    off_session: str = ''

    # OP.GG MCP
    opgg_mcp_url: str = 'https://mcp-api.op.gg/mcp'

    # LLM Providers (fallback order: groq, google)
    groq_api_key: str = ''
    google_ai_studio_token: str = ''

    # Upstash Vector (RAG few-shot example retrieval)
    upstash_vector_rest_url: str = ''
    upstash_vector_rest_token: str = ''

    # LangSmith Prompt Hub (registry-only: versioned system prompt pulled at
    # runtime, no tracing). Empty api key disables the pull the way otel_endpoint
    # gates OTel: the agent falls back to the in-code SYSTEM_PROMPT_TEMPLATE.
    langsmith_api_key: str = ''
    langsmith_prompt_name: str = 'resenhazord-agent'
    langsmith_prompt_tag: str = 'prod'

    # Agent token budget: a day's LLM tokens per sender and per group, refilled
    # continuously (needs redis_url). While enforce is off it only counts the calls
    # it would refuse. The owners (comma-separated JIDs) are exempt.
    agent_tokens_per_day_user: int = 150_000
    agent_tokens_per_day_group: int = 750_000
    agent_budget_enforce: bool = False
    owner_jids: str = ''

    # The chat on the home (ADR 0020). It is closed without both, and without redis_url,
    # web_origin and jwt_secret.
    turnstile_site_key: str = ''
    turnstile_secret: str = ''

    # ,bug files GitHub issues with this fine-grained token (Issues: write on this repo
    # only). Empty = the command replies it isn't configured. Named apart from
    # GITHUB_TOKEN so a CI runner's own token never turns filing on. Grafana and the
    # Sentry org only add links to the issue; empty leaves the link out.
    github_issues_token: str = ''
    github_repository: str = 'sandrosmarzaro/resenhazord2'
    grafana_url: str = ''
    sentry_org: str = ''

    model_config = {'env_file': '.env', 'extra': 'ignore'}

    # A shorter secret would make the media links guessable.
    MIN_MEDIA_SECRET_BYTES: ClassVar[int] = 32
    # HS256 needs a key at least as long as its hash.
    MIN_JWT_SECRET_BYTES: ClassVar[int] = 32

    @property
    def panel_ready(self) -> bool:
        return bool(self.redis_url and self.web_origin) and self._signs_sessions

    @property
    def web_chat_ready(self) -> bool:
        return bool(self.turnstile_site_key and self.turnstile_secret) and self.panel_ready

    @property
    def owner_ready(self) -> bool:
        access = self.owner_emails and self.cf_access_team_domain and self.cf_access_aud
        return bool(access and self.web_origin) and self._signs_sessions

    @property
    def _signs_sessions(self) -> bool:
        return len(self.jwt_secret.encode()) >= self.MIN_JWT_SECRET_BYTES

    @property
    def media_by_reference(self) -> bool:
        secret = self.media_url_secret.encode()
        return bool(self.media_base_url) and len(secret) >= self.MIN_MEDIA_SECRET_BYTES
