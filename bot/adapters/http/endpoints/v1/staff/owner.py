"""The owner's session in the web panel, behind Cloudflare Access."""

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import RedirectResponse

from bot.adapters.http.auth.owner_auth import OwnerAuth, owner_auth, owner_cookie
from bot.infrastructure.access.access_identity import AccessUnavailableError, InvalidAssertionError

router = APIRouter(prefix='/v1/owner')


@router.get('/session', status_code=HTTPStatus.SEE_OTHER)
async def open_session(
    auth: Annotated[OwnerAuth, Depends(owner_auth)],
    cf_access_jwt_assertion: Annotated[str | None, Header()] = None,
) -> RedirectResponse:
    if cf_access_jwt_assertion is None:
        raise HTTPException(HTTPStatus.UNAUTHORIZED)
    try:
        email = await auth.identity.email(cf_access_jwt_assertion)
    except InvalidAssertionError as error:
        raise HTTPException(HTTPStatus.UNAUTHORIZED) from error
    except AccessUnavailableError as error:
        raise HTTPException(HTTPStatus.SERVICE_UNAVAILABLE) from error
    # Checked here too, so a loose Access policy alone never makes an owner.
    if email.casefold() not in auth.emails:
        raise HTTPException(HTTPStatus.FORBIDDEN)
    response = RedirectResponse(f'{auth.origin}/ops', HTTPStatus.SEE_OTHER)
    response.set_cookie(
        owner_cookie.model.name,
        auth.tokens.issue(email),
        max_age=auth.tokens.TTL_SECONDS,
        secure=True,
        httponly=True,
        samesite='strict',
    )
    return response
