import asyncio
from pathlib import Path

import structlog

from bot.infrastructure.outside.media_links import MediaLinks
from bot.infrastructure.outside.media_spool import MediaSpool
from bot.settings import Settings

logger = structlog.get_logger()


def media_spool(settings: Settings) -> MediaSpool:
    # Discord and Telegram upload from it whether or not WhatsApp links to it.
    if settings.media_spool_dir:
        return MediaSpool(Path(settings.media_spool_dir))
    return MediaSpool.private_default()


def media_links(settings: Settings, spool: Path) -> MediaLinks | None:
    if not settings.media_base_url:
        return None
    if not settings.media_by_reference:
        logger.error('media_links_disabled', reason='MEDIA_URL_SECRET is too short')
        return None
    return MediaLinks(
        base_url=settings.media_base_url.rstrip('/'),
        secret=settings.media_url_secret.encode(),
        spool=spool,
    )


async def sweep_media(spool: MediaSpool) -> None:
    while True:
        await asyncio.to_thread(spool.sweep)
        await asyncio.sleep(spool.SWEEP_SECONDS)
