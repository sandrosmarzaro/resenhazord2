"""What each group runs the most, and the ranking over all of them for the home."""

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from bot.adapters.http.auth.member_auth import chat_key
from bot.application.usage.usage_report import UsageReport
from bot.domain.models.chats.chat_config import ChatKey
from bot.domain.models.usage.traffic import Tally

router = APIRouter(prefix='/v1')


def usage_report(request: Request) -> UsageReport:
    # Unset without Redis, where the counts start.
    report = getattr(request.app.state, 'usage_report', None)
    if report is None:
        raise HTTPException(HTTPStatus.NOT_FOUND)
    return report


Report = Annotated[UsageReport, Depends(usage_report)]


@router.get('/stats')
async def read_stats(
    key: Annotated[ChatKey, Depends(chat_key)],
    report: Report,
    days: Annotated[int | None, Query(ge=1, le=366)] = None,
) -> list[Tally]:
    """Without days, since the bot started counting."""
    return await report.of_chat(key, days)


@router.get('/public/ranking')
async def read_public_ranking(report: Report, response: Response) -> list[Tally]:
    response.headers['Cache-Control'] = f'public, max-age={report.PUBLIC_TTL_SECONDS}'
    return await report.public()
