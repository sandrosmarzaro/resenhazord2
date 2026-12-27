"""ESPN public soccer API: standings and scoreboards.

The site.web host, because site.api answers 403 to the servers' IPs.
"""

import asyncio
from dataclasses import replace
from datetime import datetime
from typing import Any, ClassVar

import structlog

from bot.data.football.espn_leagues import SCOREBOARD_LEAGUES, ScoreboardLeague
from bot.data.football.football import BR_TIMEZONE, LeagueInfo
from bot.domain.exceptions import ExternalServiceError
from bot.domain.models.football import MatchStatus, TmLiveMatch, TmStandingRow
from bot.ports.outside.http_port import HttpPort

logger = structlog.get_logger()


class EspnService:
    _STANDINGS_URL: ClassVar[str] = (
        'https://site.web.api.espn.com/apis/v2/sports/soccer/{slug}/standings'
    )

    _SCOREBOARD_URL: ClassVar[str] = (
        'https://site.web.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard'
    )
    _STATES: ClassVar[frozendict[str, MatchStatus]] = frozendict(
        {
            'pre': MatchStatus.NOT_STARTED,
            'in': MatchStatus.LIVE,
            'post': MatchStatus.FINISHED,
        }
    )
    _POSTPONED: ClassVar[str] = 'STATUS_POSTPONED'
    _HALFTIME: ClassVar[str] = 'STATUS_HALFTIME'
    _HALFTIME_LABEL: ClassVar[str] = 'Intervalo'
    UNAVAILABLE_MESSAGE: ClassVar[str] = 'A ESPN não respondeu agora, tenta de novo! ⚽'
    FIRST_STAGE: ClassVar[int] = 1
    _NON_JSON_ATTEMPTS: ClassVar[int] = 2
    _NON_JSON_RETRY_DELAY_SECONDS: ClassVar[float] = 1.0

    def __init__(self, http: HttpPort) -> None:
        self._http = http

    async def fetch_scoreboard(self) -> list[TmLiveMatch]:
        batches = await asyncio.gather(
            *(self._fetch_league_scoreboard(league) for league in SCOREBOARD_LEAGUES),
            return_exceptions=True,
        )
        matches: list[TmLiveMatch] = []
        for league, batch in zip(SCOREBOARD_LEAGUES, batches, strict=True):
            if isinstance(batch, BaseException):
                logger.warning(
                    'upstream_failed', upstream='espn', league=league.slug, error=str(batch)
                )
                continue
            matches.extend(batch)
        # An empty list would tell the user that no match is on.
        if all(isinstance(batch, BaseException) for batch in batches):
            raise ExternalServiceError(self.UNAVAILABLE_MESSAGE, detail='every league failed')
        return matches

    async def _fetch_league_scoreboard(self, league: ScoreboardLeague) -> list[TmLiveMatch]:
        payload = await self._scoreboard_payload(self._SCOREBOARD_URL.format(slug=league.slug))
        return [self._parse_event(event, league) for event in payload.get('events', [])]

    async def _scoreboard_payload(self, url: str) -> dict[str, Any]:
        # ESPN sometimes answers a success without JSON, for one league at a time.
        for _ in range(self._NON_JSON_ATTEMPTS):
            response = await self._http.get(url)
            response.raise_for_status()
            try:
                return response.json()
            except ValueError:
                await asyncio.sleep(self._NON_JSON_RETRY_DELAY_SECONDS)
        content_type = response.headers.get('content-type')
        msg = (
            f'non-JSON scoreboard: status={response.status_code} '
            f'type={content_type} size={len(response.content)}'
        )
        raise ExternalServiceError(msg)

    @classmethod
    def _parse_event(cls, event: dict[str, Any], league: ScoreboardLeague) -> TmLiveMatch:
        competition = event['competitions'][0]
        sides = {side['homeAway']: side for side in competition['competitors']}
        status = cls._status(competition['status'])
        started = status in {MatchStatus.LIVE, MatchStatus.FINISHED}
        return TmLiveMatch(
            competition_code=league.slug,
            competition_name=league.name,
            country='',
            country_flag_emoji=league.flag,
            home_team=sides['home']['team']['shortDisplayName'],
            away_team=sides['away']['team']['shortDisplayName'],
            home_score=int(sides['home']['score']) if started else None,
            away_score=int(sides['away']['score']) if started else None,
            match_time=cls._match_time(event['date'], competition['status'], status),
            status=status,
            match_id=event['id'],
        )

    @classmethod
    def _status(cls, status: dict[str, Any]) -> MatchStatus:
        if status['type']['name'] == cls._POSTPONED:
            return MatchStatus.POSTPONED
        return cls._STATES[status['type']['state']]

    @classmethod
    def _match_time(cls, kickoff: str, status: dict[str, Any], match_status: MatchStatus) -> str:
        if match_status == MatchStatus.FINISHED:
            return ''
        if match_status != MatchStatus.LIVE:
            kickoff_utc = datetime.fromisoformat(kickoff)
            return kickoff_utc.astimezone(BR_TIMEZONE).strftime('%H:%M')
        if status['type']['name'] == cls._HALFTIME:
            return cls._HALFTIME_LABEL
        return status['displayClock']

    async def fetch_standings(
        self, league: LeagueInfo, season_type: int | None = None
    ) -> list[TmStandingRow]:
        params = {'seasontype': season_type} if season_type else None
        url = self._STANDINGS_URL.format(slug=league.espn_slug)
        response = await self._http.get(url, params=params)
        response.raise_for_status()
        groups = [child['standings']['entries'] for child in response.json().get('children', [])]
        rows = [self._parse_row(entry) for entries in groups for entry in entries]
        # Ranks repeat across zones (Argentina) and inside LigaPro's mixed-stage table.
        if len({row.rank for row in rows}) < len(rows):
            return self._merge_groups(rows)
        return sorted(rows, key=lambda row: row.rank)

    @staticmethod
    def _parse_row(entry: dict[str, Any]) -> TmStandingRow:
        stats = {stat['name']: int(stat['value']) for stat in entry['stats'] if 'value' in stat}
        return TmStandingRow(
            rank=stats['rank'],
            team=entry['team']['displayName'],
            matches=stats['gamesPlayed'],
            wins=stats['wins'],
            draws=stats['ties'],
            losses=stats['losses'],
            goals_for=stats['pointsFor'],
            goals_against=stats['pointsAgainst'],
            goal_diff=stats['pointDifferential'],
            points=stats['points'],
        )

    @staticmethod
    def _merge_groups(rows: list[TmStandingRow]) -> list[TmStandingRow]:
        ordered = sorted(rows, key=lambda row: (-row.points, -row.goal_diff, -row.goals_for))
        return [replace(row, rank=position) for position, row in enumerate(ordered, start=1)]
