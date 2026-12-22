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

from bot.infrastructure.runtime_metrics import HostGauges

_meter = metrics.get_meter(__name__)

_retries = _meter.create_counter(
    'command.retries', unit='1', description='Command retries scheduled'
)
_dlq = _meter.create_counter(
    'command.dlq', unit='1', description='Commands dead-lettered after exhausting retries'
)
# The agent's NL->command mapping is not a broker command span, so its RED
# metrics can't be derived by the spanmetrics connector. This counter carries
# the outcome, provider, and prompt version so Grafana can chart which prompt
# version and provider produce which mapping outcomes.
_agent_mappings = _meter.create_counter(
    'agent.mappings', unit='1', description='Agent natural-language to command mappings'
)

# Whether the command the agent ran was among the examples retrieval handed the
# LLM: hits over all judged runs is the retrieval recall@k on real traffic.
_agent_retrievals = _meter.create_counter(
    'agent.retrievals', unit='1', description='Agent runs judged on the retrieved examples'
)

# What the providers report the agent's LLM calls cost, and the calls a token
# budget refused (or would refuse in a dry run): together they size the budgets.
_agent_tokens = _meter.create_counter(
    'agent.tokens', unit='1', description='LLM tokens the agent spent'
)
_agent_budget_rejections = _meter.create_counter(
    'agent.budget.rejections', unit='1', description='Agent LLM calls over a token budget'
)


# Every caught upstream failure already logs `upstream_failed` with a named
# upstream (31 call sites); the logging pipeline counts them here, so integration
# health is a metric without touching each site.
_upstream_failures = _meter.create_counter(
    'upstream.failures', unit='1', description='Third-party API failures the bot caught'
)


def record_upstream_failure(upstream: str) -> None:
    _upstream_failures.add(1, {'upstream': upstream})


# Saturation of the broker consumer: deliveries held at once (prefetch caps it at
# 4 for commands, 1 for the exclusive queue) and how long an exclusive command (,dl)
# waited in its queue.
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


# Commands the gate turned away, by reason, so a flow table can show how many
# matched commands never ran and why, and a compliance view the NSFW ones.
_rejections = _meter.create_counter(
    'command.rejections', unit='1', description='Matched commands the gate refused to run'
)


def record_rejection(reason: str, command: str, scope: str) -> None:
    _rejections.add(1, {'reason': reason, 'command.name': command, 'command.scope': scope})


# Items an NSFW source returned that the minors denylist dropped, by source.
_minors_dropped = _meter.create_counter(
    'compliance.minors_dropped', unit='1', description='NSFW items dropped by the minors filter'
)


def record_minors_drop(source: str) -> None:
    _minors_dropped.add(1, {'source': source})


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
    # Stamp the same dimensions on the enclosing command.handle span so a single
    # trace can be tied to the prompt version and outcome that produced it.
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
