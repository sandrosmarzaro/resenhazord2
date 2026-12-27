"""FastAPI entry point — run with: uvicorn bot.main:app"""

from bot.adapters.http.app import app
from bot.infrastructure.observability.logging import configure_logging
from bot.infrastructure.observability.otel import init_otel
from bot.infrastructure.observability.sentry import init_sentry
from bot.settings import Settings

settings = Settings()
configure_logging()
init_sentry(settings.sentry_dsn)
init_otel(settings, app)

__all__ = ['app']
