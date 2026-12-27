"""At what hour each command runs, and who uses the chat on the home (ADR 0020)."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from bot.adapters.http.auth.staff_auth import staff_with
from bot.application.usage.visit_log import VisitLog
from bot.domain.models.people.owner_scope import OwnerScope
from bot.domain.models.usage.usage_map import UsageMap, Visitor
from bot.infrastructure.usage.moment_store import MomentFilter, SqlMomentStore
from bot.infrastructure.usage.visit_store import SqlVisitStore

router = APIRouter(prefix='/v1/usage', dependencies=[Depends(staff_with(OwnerScope.USAGE))])


@router.get('/map')
async def read_map(
    store: Annotated[SqlMomentStore, Depends()],
    days: Annotated[int, Query(ge=1, le=366)] = 30,
    platform: Annotated[str | None, Query(max_length=16)] = None,
    country: Annotated[str | None, Query(max_length=3)] = None,
) -> UsageMap:
    """An empty country is the commands from nobody knows where."""
    return await store.map(MomentFilter(_since(days), platform, country))


@router.get('/visitors', dependencies=[Depends(staff_with(OwnerScope.OPS))])
async def read_visitors(
    store: Annotated[SqlVisitStore, Depends()],
    days: Annotated[int, Query(ge=1, le=VisitLog.KEPT_DAYS)] = 30,
) -> list[Visitor]:
    """Only for the owner: it lists network addresses."""
    return await store.busiest(_since(days))


def _since(days: int) -> datetime:
    return datetime.now(UTC) - timedelta(days=days)
