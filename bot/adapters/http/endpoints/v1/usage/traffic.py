"""Who knocks on the site: probes, blocked requests and visitors (ADR 0018)."""

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from bot.adapters.http.auth.staff_auth import staff_with
from bot.application.usage.traffic_report import TrafficReport
from bot.domain.models.people.owner_scope import OwnerScope
from bot.domain.models.usage.traffic import Traffic
from bot.infrastructure.usage.cloudflare_analytics import AnalyticsUnavailableError

router = APIRouter(prefix='/v1/ops/traffic', dependencies=[Depends(staff_with(OwnerScope.OPS))])


def traffic_report(request: Request) -> TrafficReport:
    # Unset until the Cloudflare analytics settings are.
    report = getattr(request.app.state, 'traffic_report', None)
    if report is None:
        raise HTTPException(HTTPStatus.NOT_FOUND)
    return report


@router.get('')
async def read_traffic(
    report: Annotated[TrafficReport, Depends(traffic_report)],
    days: Annotated[int, Query(ge=1, le=7)] = 7,
) -> Traffic:
    try:
        return await report.of_last(days)
    except AnalyticsUnavailableError as error:
        raise HTTPException(HTTPStatus.SERVICE_UNAVAILABLE) from error
