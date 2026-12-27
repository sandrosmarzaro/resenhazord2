"""Chat platform connection status."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from bot.adapters.http.auth.staff_auth import staff_with
from bot.adapters.http.schemas.bot import PlatformResponse
from bot.domain.models.people.owner_scope import OwnerScope
from bot.infrastructure.platform.platform_supervisor import PlatformSupervisor

router = APIRouter(prefix='/v1/ops/platforms', dependencies=[Depends(staff_with(OwnerScope.OPS))])


def platform_supervisor(request: Request) -> PlatformSupervisor:
    return request.app.state.platforms


@router.get('')
async def list_platforms(
    supervisor: Annotated[PlatformSupervisor, Depends(platform_supervisor)],
) -> list[PlatformResponse]:
    return [
        PlatformResponse(name=name, status=status) for name, status in supervisor.statuses().items()
    ]
