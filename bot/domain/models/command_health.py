from dataclasses import dataclass


@dataclass(frozen=True)
class CommandHealth:
    name: str
    # Each retry of a failed command is a run too.
    runs: int
    failures: int
    # The type of the most common error.
    common_error: str | None
