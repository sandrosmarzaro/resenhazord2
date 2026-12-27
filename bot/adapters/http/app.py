"""The FastAPI app: its routes, and the startup that serves them."""

from functools import partial

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from bot.adapters.http.endpoints.media import router as media_router
from bot.adapters.http.endpoints.v1.bot.announcements import router as announcements_router
from bot.adapters.http.endpoints.v1.bot.curation import member_router as suggestions_router
from bot.adapters.http.endpoints.v1.bot.curation import router as curation_router
from bot.adapters.http.endpoints.v1.bot.dlq import router as dlq_router
from bot.adapters.http.endpoints.v1.bot.flags import router as flags_router
from bot.adapters.http.endpoints.v1.bot.health import router as health_router
from bot.adapters.http.endpoints.v1.bot.platforms import router as platforms_router
from bot.adapters.http.endpoints.v1.bot.whatsapp import router as whatsapp_router
from bot.adapters.http.endpoints.v1.group.blocks import router as blocks_router
from bot.adapters.http.endpoints.v1.group.chats import router as chats_router
from bot.adapters.http.endpoints.v1.group.config import router as config_router
from bot.adapters.http.endpoints.v1.staff.audit import router as audit_router
from bot.adapters.http.endpoints.v1.staff.auth import router as auth_router
from bot.adapters.http.endpoints.v1.staff.devs import router as devs_router
from bot.adapters.http.endpoints.v1.staff.owner import router as owner_router
from bot.adapters.http.endpoints.v1.staff.staff import router as staff_router
from bot.adapters.http.endpoints.v1.usage.command_health import router as command_health_router
from bot.adapters.http.endpoints.v1.usage.stats import router as stats_router
from bot.adapters.http.endpoints.v1.usage.traffic import router as traffic_router
from bot.adapters.http.endpoints.v1.usage.usage import router as usage_router
from bot.adapters.http.endpoints.v1.web_chat import router as web_chat_router
from bot.composition.startup import lifespan
from bot.settings import Settings


def allow_panel(fastapi_app: FastAPI, origin: str) -> None:
    # The panel lives on another host and sends its cookie, so the browser asks first.
    if origin:
        fastapi_app.add_middleware(
            CORSMiddleware,
            allow_origins=[origin],
            allow_credentials=True,
            allow_methods=['GET', 'POST', 'PUT', 'DELETE'],
            allow_headers=['Content-Type'],
            expose_headers=['Retry-After'],
        )


settings = Settings()
app = FastAPI(title='Resenhazord2 Python Core', lifespan=partial(lifespan, settings))
allow_panel(app, settings.web_origin)
for router in (
    health_router,
    platforms_router,
    traffic_router,
    dlq_router,
    whatsapp_router,
    media_router,
    auth_router,
    config_router,
    owner_router,
    staff_router,
    stats_router,
    web_chat_router,
    usage_router,
    suggestions_router,
    curation_router,
    audit_router,
    flags_router,
    blocks_router,
    devs_router,
    command_health_router,
    chats_router,
    announcements_router,
):
    app.include_router(router)
