from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from structlog.testing import capture_logs

from bot.application.conversation.agent_metrics import record_agent_mapping, record_agent_retrieval


class TestAgentMapping:
    def test_record_agent_mapping_carries_outcome_provider_and_version(self, mocker):
        mappings = mocker.patch('bot.application.conversation.agent_metrics._mappings')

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
        mocker.patch('bot.application.conversation.agent_metrics._mappings')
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
        retrievals = mocker.patch('bot.application.conversation.agent_metrics._retrievals')

        record_agent_retrieval('confirmed', hit=True)

        retrievals.add.assert_called_once_with(
            1, {'agent.outcome': 'confirmed', 'agent.retrieval.hit': 'true'}
        )

    def test_a_judged_run_is_logged_too(self):
        with capture_logs() as logs:
            record_agent_retrieval('command', hit=False)

        assert logs == [
            {
                'event': 'agent_examples_judged',
                'outcome': 'command',
                'hit': False,
                'log_level': 'info',
            }
        ]
