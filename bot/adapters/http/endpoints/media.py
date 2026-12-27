"""Reply media the gateway fetches by reference (#437)."""

from http import HTTPStatus
from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse

from bot.infrastructure.outside.media_links import MediaLinkError, MediaLinks

logger = structlog.get_logger()
router = APIRouter()


def media_links(request: Request) -> MediaLinks:
    # Unset until MEDIA_BASE_URL and MEDIA_URL_SECRET are, and then the route serves nothing.
    links = getattr(request.app.state, 'media_links', None)
    if links is None:
        raise HTTPException(HTTPStatus.NOT_FOUND)
    return links


@router.get('/media/{media_id}')
async def media(
    media_id: str,
    exp: int,
    sig: str,
    links: Annotated[MediaLinks, Depends(media_links)],
) -> FileResponse:
    try:
        path = links.open(media_id, exp, sig)
    except MediaLinkError as error:
        # One answer for every refusal, so a probe learns nothing about the spool.
        logger.warning('media_link_refused', reason=str(error))
        raise HTTPException(HTTPStatus.NOT_FOUND) from error
    # Starlette answers a Range request with 206, for a fetch that is retried mid-file.
    return FileResponse(path, media_type='application/octet-stream')
