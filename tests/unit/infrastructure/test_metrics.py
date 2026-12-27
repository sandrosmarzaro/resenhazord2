from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from bot.infrastructure.observability.metrics import (
    record_agent_budget_rejection,
    record_agent_mapping,
    record_agent_retrieval,
    record_agent_tokens,
    record_dlq,
    record_retry,
)


class TestRetryAndDlq:
    def test_record_retry_increments_retry_counter(self, mocker):
        retries = mocker.patch('bot.infrastructure.observability.metrics._retries')

        record_retry()

        retries.add.assert_called_once_with(1)

    def test_record_dlq_increments_dlq_counter(self, mocker):
        dlq = mocker.patch('bot.infrastructure.observability.metrics._dlq')

        record_dlq()

        dlq.add.assert_called_once_with(1)


class TestAgentMapping:
    def test_record_agent_mapping_carries_outcome_provider_and_version(self, mocker):
        mappings = mocker.patch('bot.infrastructure.observability.metrics._agent_mappings')

        record_agent_mapping('command', 'github', 'c0ffee')

        mappings.add.assert_called_once_with(
            1,
            {
                'agent.outcome': 'command',
                'agent.provider': 'github',
                'agent.prompt.version': 'c0ffee',
            },
        )

    def test_record_agent_mapping_stamps_current_span(self, mocker):
        mocker.patch('bot.infrastructure.observability.metrics._agent_mappings')
        exporter = InMemorySpanExporter()
        provider = TracerProvider()
        provider.add_span_processor(SimpleSpanProcessor(exporter))

        with provider.get_tracer('test').start_as_current_span('command.handle'):
            record_agent_mapping('command', 'github', 'c0ffee')

        attributes = exporter.get_finished_spans()[0].attributes
        assert attributes['agent.outcome'] == 'command'
        assert attributes['agent.provider'] == 'github'
        assert attributes['agent.prompt.version'] == 'c0ffee'


class TestAgentRetrieval:
    def test_record_agent_retrieval_carries_the_outcome_and_the_hit(self, mocker):
        retrievals = mocker.patch('bot.infrastructure.observability.metrics._agent_retrievals')

        record_agent_retrieval('confirmed', hit=True)

        retrievals.add.assert_called_once_with(
            1, {'agent.outcome': 'confirmed', 'agent.retrieval.hit': 'true'}
        )


class TestAgentBudget:
    def test_record_agent_tokens_adds_the_reported_usage(self, mocker):
        tokens = mocker.patch('bot.infrastructure.observability.metrics._agent_tokens')

        record_agent_tokens(7460)

        tokens.add.assert_called_once_with(7460)

    def test_record_agent_budget_rejection_carries_the_scope_and_the_mode(self, mocker):
        rejections = mocker.patch(
            'bot.infrastructure.observability.metrics._agent_budget_rejections'
        )

        record_agent_budget_rejection('group', enforced=False)

        rejections.add.assert_called_once_with(
            1, {'agent.budget.scope': 'group', 'agent.budget.enforced': 'false'}
        )
