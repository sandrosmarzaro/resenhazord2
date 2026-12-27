"""Application settings loaded from environment variables."""

from typing import ClassVar

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Sentry
    sentry_dsn: str | None = None

    # Empty turns the export off.
    otel_exporter_otlp_endpoint: str = ''
    otel_exporter_otlp_headers: str = ''
    otel_service_name: str = 'bot'

    # MongoDB
    mongodb_uri: str = 'mongodb://localhost:27017/resenhazord2'
    mongodb_db_name: str = 'resenhazord2'

    # Postgres, on the core node only.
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

    # Both set, large media goes to the gateway as a signed link (#437).
    media_base_url: str = ''
    media_url_secret: str = ''
    # Empty: a private folder in the system's temp directory.
    media_spool_dir: str = ''

    # Web panel (ADR 0014): closed with any of these or REDIS_URL unset.
    jwt_secret: str = ''
    web_origin: str = ''
    # The owner's side of the panel, behind Cloudflare Access.
    owner_emails: str = ''
    cf_access_team_domain: str = ''
    cf_access_aud: str = ''
    # What the owner sees of the site's traffic (ADR 0018).
    cloudflare_analytics_token: str = ''
    cloudflare_account_id: str = ''
    cloudflare_zone_id: str = ''

    # Change both together, after emptying the subscriber table (ADR 0019).
    contact_encryption_key: str = ''
    contact_hash_key: str = ''

    # A Netscape cookies file, for sources behind a login.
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

    # Without the key, the prompt is the one in the code.
    langsmith_api_key: str = ''
    langsmith_prompt_name: str = 'resenhazord-agent'
    langsmith_prompt_tag: str = 'prod'

    # Per sender and per group. Without enforce it only counts what it would refuse.
    agent_tokens_per_day_user: int = 150_000
    agent_tokens_per_day_group: int = 750_000
    agent_budget_enforce: bool = False
    owner_jids: str = ''

    # The chat on the home (ADR 0020).
    turnstile_site_key: str = ''
    turnstile_secret: str = ''

    # Named apart from GITHUB_TOKEN, so CI's own token never turns ,bug on.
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
