"""Which commands break the most."""

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from bot.adapters.http.auth.staff_auth import staff_with
from bot.application.usage.health_log import HealthLog
from bot.domain.models.people.owner_scope import OwnerScope
from bot.domain.models.usage.command_health import CommandHealth

router = APIRouter(prefix='/v1/health', dependencies=[Depends(staff_with(OwnerScope.HEALTH))])


def health_log(request: Request) -> HealthLog:
    # Unset without Redis, where the counts live.
    log = getattr(request.app.state, 'health_log', None)
    if log is None:
        raise HTTPException(HTTPStatus.NOT_FOUND)
    return log


@router.get('/commands')
async def read_health(
    log: Annotated[HealthLog, Depends(health_log)],
    days: Annotated[int, Query(ge=1, le=HealthLog.MAX_DAYS)] = 1,
) -> list[CommandHealth]:
    return await log.of_last(days)
