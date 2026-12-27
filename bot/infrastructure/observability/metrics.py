"""Application metrics via the OTel meter.

Only the domain counters live here: retry and dead-letter events, which are
our own retry-ladder semantics (ADR 0004), not something any instrumentation
can derive. The RED metrics (rate/errors/duration) are derived from the
`command.handle` span by the spanmetrics connector in the core Alloy collector,
dimensioned by the `command.outcome` span attribute — so no manual counter or
histogram for those. The meter resolves to the global provider `init_otel`
installs (a proxy until then), so recording is a no-op when OTel is disabled.
"""

from opentelemetry import metrics, trace

from bot.infrastructure.observability.runtime_metrics import HostGauges

_meter = metrics.get_meter(__name__)

_retries = _meter.create_counter(
    'command.retries', unit='1', description='Command retries scheduled'
)
_dlq = _meter.create_counter(
    'command.dlq', unit='1', description='Commands dead-lettered after exhausting retries'
)
# Not a broker span, so the spanmetrics connector can't derive it.
_agent_mappings = _meter.create_counter(
    'agent.mappings', unit='1', description='Agent natural-language to command mappings'
)

# Hits over all runs are the retrieval's recall on real traffic.
_agent_retrievals = _meter.create_counter(
    'agent.retrievals', unit='1', description='Agent runs judged on the retrieved examples'
)

# With the calls that a budget refused, or would refuse in a dry run.
_agent_tokens = _meter.create_counter(
    'agent.tokens', unit='1', description='LLM tokens the agent spent'
)
_agent_budget_rejections = _meter.create_counter(
    'agent.budget.rejections', unit='1', description='Agent LLM calls over a token budget'
)


# Counted from the upstream_failed logs, so no call site needs to know of it.
_upstream_failures = _meter.create_counter(
    'upstream.failures', unit='1', description='Third-party API failures the bot caught'
)


def record_upstream_failure(upstream: str) -> None:
    _upstream_failures.add(1, {'upstream': upstream})


# The prefetch caps it at 4 commands and 1 exclusive.
_in_flight = _meter.create_up_down_counter(
    'command.in_flight', unit='1', description='Command deliveries being processed'
)
_lane_wait = _meter.create_histogram(
    'command.lane_wait',
    unit='ms',
    description='Time an exclusive command waited for its lane',
    explicit_bucket_boundaries_advisory=(10, 100, 1000, 5000, 10000, 30000, 60000, 120000),
)


def track_in_flight(delta: int) -> None:
    _in_flight.add(delta)
    HostGauges.track_in_flight(delta)


def record_lane_wait(milliseconds: float) -> None:
    _lane_wait.record(milliseconds)


_rejections = _meter.create_counter(
    'command.rejections', unit='1', description='Matched commands the gate refused to run'
)


def record_rejection(reason: str, command: str, scope: str) -> None:
    _rejections.add(1, {'reason': reason, 'command.name': command, 'command.scope': scope})


def record_retry() -> None:
    _retries.add(1)


def record_dlq() -> None:
    _dlq.add(1)


def record_agent_mapping(outcome: str, provider: str, prompt_version: str) -> None:
    dimensions = {
        'agent.outcome': outcome,
        'agent.provider': provider,
        'agent.prompt.version': prompt_version,
    }
    _agent_mappings.add(1, dimensions)
    # The same on the span, so a trace tells its prompt version and outcome.
    span = trace.get_current_span()
    for key, value in dimensions.items():
        span.set_attribute(key, value)


def record_agent_retrieval(outcome: str, *, hit: bool) -> None:
    _agent_retrievals.add(1, {'agent.outcome': outcome, 'agent.retrieval.hit': str(hit).lower()})


def record_agent_tokens(tokens: int) -> None:
    _agent_tokens.add(tokens)


def record_agent_budget_rejection(scope: str, *, enforced: bool) -> None:
    dimensions = {'agent.budget.scope': scope, 'agent.budget.enforced': str(enforced).lower()}
    _agent_budget_rejections.add(1, dimensions)
