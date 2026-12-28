from bot.infrastructure.observability.metrics import (
    record_agent_budget_rejection,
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
