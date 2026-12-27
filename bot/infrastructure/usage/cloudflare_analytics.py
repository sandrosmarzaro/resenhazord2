import asyncio
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, ClassVar

import httpx

from bot.domain.models.usage.traffic import Blocked, Probes, Tally, Traffic
from bot.infrastructure.outside.http_client import HttpClient


class AnalyticsUnavailableError(Exception):
    """Raised when Cloudflare refuses or doesn't answer an analytics query."""


@dataclass(frozen=True)
class CloudflareAnalytics:
    """The probes, the blocked requests and the visitors that Cloudflare counted."""

    account_id: str
    zone_id: str
    site: str
    token: str = field(repr=False)

    _API: ClassVar[str] = 'https://api.cloudflare.com/client/v4'
    _MAX_ROWS: ClassVar[int] = 10
    _MAX_EVENTS: ClassVar[int] = 10_000
    _MAX_COUNTRIES: ClassVar[int] = 300
    _MAX_DAYS: ClassVar[int] = 7
    # What the Worker writes in each position: workers/decoy/src/index.ts.
    _PROBE_COLUMNS: ClassVar[frozendict[str, tuple[str, ...]]] = frozendict(
        paths=('blob2',),
        countries=('blob5',),
        regions=('blob6', 'blob5'),
        networks=('blob7',),
        addresses=('blob4', 'blob5'),
        user_agents=('blob8',),
    )
    _BLOCKED_FIELDS: ClassVar[frozendict[str, str]] = frozendict(
        paths='clientRequestPath',
        countries='clientCountryName',
        networks='clientASNDescription',
        sources='source',
    )
    # The decoys that answer 200: workers/decoy/src/canary.ts and maze.ts.
    _BAITS: ClassVar[tuple[str, ...]] = ('/.env', '/backup')
    _STOPPED: ClassVar[tuple[str, ...]] = (
        'block',
        'challenge',
        'jschallenge',
        'managed_challenge',
    )

    async def traffic(self, days: int) -> Traffic:
        try:
            probes, (blocked, visitors) = await asyncio.gather(
                self._probes(days), self._zone_traffic(days)
            )
        except (httpx.HTTPError, ValueError, LookupError, TypeError) as error:
            raise AnalyticsUnavailableError from error
        return Traffic(probes=probes, blocked=blocked, visitors=visitors)

    async def _probes(self, days: int) -> Probes:
        [total], tops = await asyncio.gather(
            self._sql('SELECT SUM(_sample_interval) AS hits', days),
            asyncio.gather(
                *(self._top_probes(columns, days) for columns in self._PROBE_COLUMNS.values())
            ),
        )
        rankings = dict(zip(self._PROBE_COLUMNS, tops, strict=True))
        return Probes(total=int(total['hits'] or 0), **rankings)

    async def _top_probes(self, columns: tuple[str, ...], days: int) -> list[Tally]:
        names = ', '.join(columns)
        rows = await self._sql(
            f'SELECT {names}, SUM(_sample_interval) AS hits',
            days,
            f'GROUP BY {names} ORDER BY hits DESC LIMIT {self._MAX_ROWS}',
        )
        return [
            Tally(name=', '.join(filter(None, map(row.get, columns))), count=int(row['hits']))
            for row in rows
        ]

    async def _sql(self, select: str, days: int, rest: str = '') -> list[dict[str, Any]]:
        since = f"timestamp > NOW() - INTERVAL '{days}' DAY"
        response = await HttpClient.post(
            f'{self._API}/accounts/{self.account_id}/analytics_engine/sql',
            headers=self._headers,
            content=f'{select} FROM decoy_probes WHERE {since} {rest} FORMAT JSON',
        )
        response.raise_for_status()
        return response.json()['data']

    async def _zone_traffic(self, days: int) -> tuple[Blocked, list[Tally]]:
        response = await HttpClient.post(
            f'{self._API}/graphql', headers=self._headers, json={'query': self._zone_query(days)}
        )
        response.raise_for_status()
        # A refused query also answers 200, with a null data and the reasons in errors.
        [zone] = response.json()['data']['viewer']['zones']
        listed = [zone[f'blocked{day}'] for day in self._days_ago(days)]
        events = [event for day in listed for event in day]
        visitors = Counter[str]()
        for day in self._days_ago(days):
            for group in zone[f'visitors{day}']:
                visitors[group['dimensions']['clientCountryName']] += group['count']
        blocked = Blocked(
            total=len(events),
            capped=any(len(day) >= self._MAX_EVENTS for day in listed),
            **{
                name: self._top(Counter(event[column] or '' for event in events).items())
                for name, column in self._BLOCKED_FIELDS.items()
            },
        )
        return blocked, self._top(visitors.items())

    def _zone_query(self, days: int) -> str:
        # The free plan may cap how long one query spans, so each day is its own.
        now = datetime.now(UTC).replace(microsecond=0)
        spans = [
            f'datetime_geq: "{(now - timedelta(days=day + 1)).isoformat()}", '
            f'datetime_lt: "{(now - timedelta(days=day)).isoformat()}"'
            for day in self._days_ago(days)
        ]
        stopped = ', '.join(f'"{action}"' for action in self._STOPPED)
        fields = ' '.join(self._BLOCKED_FIELDS.values())
        baits = ', '.join(f'{{clientRequestPath_notlike: "{path}%"}}' for path in self._BAITS)
        parts = [
            f'blocked{day}: firewallEventsAdaptive(limit: {self._MAX_EVENTS}, '
            f'filter: {{{span}, action_in: [{stopped}]}}) {{ {fields} }}\n'
            # A block and most decoys answer 4xx. The baits answer 200 and are left out by path.
            f'visitors{day}: httpRequestsAdaptiveGroups(limit: {self._MAX_COUNTRIES}, '
            f'filter: {{{span}, clientRequestHTTPHost: "{self.site}", '
            f'requestSource: "eyeball", edgeResponseStatus_lt: 400, AND: [{baits}]}}) '
            '{ count dimensions { clientCountryName } }'
            for day, span in enumerate(spans)
        ]
        body = '\n'.join(parts)
        return f'{{ viewer {{ zones(filter: {{zoneTag: "{self.zone_id}"}}) {{\n{body}\n}} }} }}'

    def _days_ago(self, days: int) -> list[int]:
        # The days asked for only filter, so no request sets how long a loop runs.
        return [day for day in range(self._MAX_DAYS) if day < days]

    def _top(self, counts: Iterable[tuple[str, int]]) -> list[Tally]:
        ranked = sorted(counts, key=lambda item: -item[1])[: self._MAX_ROWS]
        return [Tally(name=name, count=count) for name, count in ranked]

    @property
    def _headers(self) -> dict[str, str]:
        return {'Authorization': f'Bearer {self.token}'}
