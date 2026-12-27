from dataclasses import dataclass

FILING_IN_PROGRESS = 'in_progress'


@dataclass(frozen=True)
class FiledIssue:
    number: int
    url: str
