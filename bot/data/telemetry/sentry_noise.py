"""Expected, self-healing exceptions filtered out of Sentry as noise."""

# The LLM chain absorbs a 429 and answers with the next provider.
ABSORBED_EXCEPTION_NAMES: frozenset[str] = frozenset({'RateLimitError'})

# The broker refuses while the edge is briefly away, and aio_pika reconnects by itself.
BROKER_REFUSAL_EXCEPTION_NAME = 'AMQPConnectionError'
BROKER_REFUSAL_MARKER = 'Connection refused'

# A failure to export telemetry isn't an error of the app, and the exporters retry by themselves.
TELEMETRY_LOGGER_PATTERNS: frozenset[str] = frozenset({'opentelemetry.*'})
