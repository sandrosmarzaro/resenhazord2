from datetime import UTC, datetime
from typing import Any

from opentelemetry import trace
from opentelemetry.trace import format_trace_id

from bot.domain.shared.run_listener import FinishedRun
from bot.domain.shared.telemetry_redactor import TelemetryRedactor
from bot.infrastructure.bug_report.failure_snapshot import FailureSnapshot


def describe_run(run: FinishedRun) -> dict[str, Any]:
    """A run as a bug report shows it. Call it while the run's span is the current one."""
    context = trace.get_current_span().get_span_context()
    options = {key: TelemetryRedactor.value(value) for key, value in run.parsed.options.items()}
    # The user's redacted text is kept on purpose: it is what reproduces the bug.
    return {
        'command': run.command,
        'text': TelemetryRedactor.value(run.text),
        'flags': sorted(run.parsed.flags),
        'options': options,
        'args': TelemetryRedactor.value(run.parsed.rest),
        'started_at': run.started_at.isoformat(),
        'finished_at': datetime.now(UTC).isoformat(),
        'duration_ms': run.duration_ms,
        'outcome': run.outcome,
        'trace_id': format_trace_id(context.trace_id) if context.is_valid else None,
        'failure': FailureSnapshot.of(run.failure) if run.failure else None,
    }
