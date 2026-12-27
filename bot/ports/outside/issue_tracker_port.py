from typing import Protocol

from bot.domain.models.filed_issue import FiledIssue


class IssueTrackerPort(Protocol):
    async def create(self, title: str, body: str, labels: list[str]) -> FiledIssue: ...
