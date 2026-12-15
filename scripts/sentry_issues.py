"""Print the Sentry issues that should become GitHub issues, one JSON object per line.

    uv run python -m scripts.sentry_issues

Sentry's free plan alerts only by email, so the sentry-issues workflow runs this and
files what it prints. It reads the unresolved high-priority production issues seen in
the last day, the ones the email alert sends. The repo is public: each body keeps the
exception, the bot's own frames and the Sentry link, redacted, and leaves out the log
message, breadcrumbs, tags and request data, which carry chat ids and infra hosts.
Needs a Sentry token with event:read in SENTRY_AUTH_TOKEN.
"""

import json
import re
from dataclasses import asdict, dataclass
from typing import Any

import httpx
from pydantic_settings import BaseSettings, SettingsConfigDict

from bot.infrastructure.telemetry_redactor import TelemetryRedactor

_API = 'https://sentry.io/api/0'
_QUERY = 'is:unresolved issue.priority:high lastSeen:-24h'
_ENVIRONMENT = 'production'
_TIMEOUT_SECONDS = 30
_TITLE_CHARS = 120
# ffmpeg and yt-dlp put their banner first and the cause last.
_EXCEPTION_TAIL_CHARS = 1500
_FENCE_CHARS = 3
_MISSING = 'SENTRY_AUTH_TOKEN must be set to read the Sentry issues'


class SentrySettings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')

    sentry_auth_token: str = ''
    sentry_org: str = 'smarzaro'
    sentry_project: str = 'resenhazord2'


@dataclass(frozen=True)
class GithubIssue:
    short_id: str
    title: str
    body: str


def new_issues(settings: SentrySettings) -> list[GithubIssue]:
    with httpx.Client(
        base_url=_API,
        headers={'Authorization': f'Bearer {settings.sentry_auth_token}'},
        timeout=_TIMEOUT_SECONDS,
    ) as client:
        issues = _get(
            client,
            f'/projects/{settings.sentry_org}/{settings.sentry_project}/issues/',
            params={'query': _QUERY, 'environment': _ENVIRONMENT},
        )
        return [
            _github_issue(
                issue,
                _get(
                    client,
                    f'/organizations/{settings.sentry_org}/issues/{issue["id"]}/events/latest/',
                    params={'environment': _ENVIRONMENT},
                ),
            )
            for issue in issues
        ]


def _get(client: httpx.Client, path: str, params: dict[str, str] | None = None) -> Any:
    response = client.get(path, params=params)
    response.raise_for_status()
    return response.json()


def _github_issue(issue: dict, event: dict) -> GithubIssue:
    title = TelemetryRedactor.text(issue['title'])
    facts = (
        f'**[{issue["shortId"]}]({issue["permalink"]})** · {issue["level"]} · '
        f'priority {issue["priority"]} · {issue["count"]} events · '
        f'first seen {issue["firstSeen"]} · last seen {issue["lastSeen"]} · {_ENVIRONMENT}'
    )
    # A message event, such as agent_unavailable, has no culprit.
    culprit = [f'`{TelemetryRedactor.text(issue["culprit"])}`'] if issue['culprit'] else []
    sections = [facts, *culprit, *_exceptions(event)]
    return GithubIssue(
        short_id=issue['shortId'],
        title=f'{issue["shortId"]}: {title}'[:_TITLE_CHARS],
        body='\n\n'.join(sections),
    )


def _exceptions(event: dict) -> list[str]:
    values = [
        value
        for entry in event['entries']
        if entry['type'] == 'exception'
        for value in entry['data']['values']
    ]
    return [_exception(value) for value in values]


def _exception(value: dict) -> str:
    message = TelemetryRedactor.text(value['value'] or '')[-_EXCEPTION_TAIL_CHARS:]
    frames: list[dict] = (value.get('stacktrace') or {}).get('frames') or []
    stack = '\n'.join(
        f'{frame["module"]}:{frame["lineNo"]} in {frame["function"]}'
        for frame in frames
        if frame['inApp']
    )
    return f'{_code_block(f"{value['type']}: {message}")}\n\n{_code_block(stack)}'


# A fence longer than any backtick run inside, so a message can't close it and render
# markdown or @mentions in a public issue.
def _code_block(text: str) -> str:
    longest = max((len(run) for run in re.findall('`+', text)), default=0)
    fence = '`' * max(_FENCE_CHARS, longest + 1)
    return f'{fence}\n{text}\n{fence}'


if __name__ == '__main__':
    configured = SentrySettings()
    if not configured.sentry_auth_token:
        raise SystemExit(_MISSING)
    for github_issue in new_issues(configured):
        print(json.dumps(asdict(github_issue)))
