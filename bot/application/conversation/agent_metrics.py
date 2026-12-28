"""What the agent counts, through the OTel API, which does nothing while telemetry is off."""

import structlog
from opentelemetry import metrics, trace

logger = structlog.get_logger()

_meter = metrics.get_meter(__name__)

_mappings = _meter.create_counter(
    'agent.mappings', unit='1', description='Agent natural-language to command mappings'
)
# Hits over all runs are the retrieval's recall on real traffic.
_retrievals = _meter.create_counter(
    'agent.retrievals', unit='1', description='Agent runs judged on the retrieved examples'
)


def record_agent_mapping(outcome: str, provider: str, prompt_version: str) -> None:
    dimensions = {
        'agent.outcome': outcome,
        'agent.provider': provider,
        'agent.prompt.version': prompt_version,
    }
    _mappings.add(1, dimensions)
    # The same on the span, so a trace tells its prompt version and outcome.
    span = trace.get_current_span()
    for key, value in dimensions.items():
        span.set_attribute(key, value)


def record_agent_retrieval(outcome: str, *, hit: bool) -> None:
    _retrievals.add(1, {'agent.outcome': outcome, 'agent.retrieval.hit': str(hit).lower()})
    # A counter misses events this rare, so the dashboard reads the log.
    logger.info('agent_examples_judged', outcome=str(outcome), hit=hit)
