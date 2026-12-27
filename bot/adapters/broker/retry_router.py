import json
from typing import Any, ClassVar

import structlog

from bot.data.platform.broker_topology import DEFAULT_EXCHANGE, RETRY_LADDER
from bot.domain.exceptions import DownloadError, ExternalServiceError
from bot.infrastructure.observability.metrics import record_dlq, record_retry
from bot.ports.platform.broker_port import BrokerPort

logger = structlog.get_logger()


class RetryRouter:
    MAX_ATTEMPTS: ClassVar[int] = 3
    DOWNLOAD_MAX_ATTEMPTS: ClassVar[int] = 1

    def __init__(self, broker: BrokerPort, dlq_queue: str) -> None:
        self._broker = broker
        self._dlq_queue = dlq_queue

    async def route(
        self, envelope: dict[str, Any], error: ExternalServiceError, attempt: int
    ) -> bool:
        """Park the envelope in its ladder step, or dead-letter it. True when a retry is set."""
        if attempt < self._max_attempts(error):
            logger.warning('command_retry_scheduled', attempts=attempt, error=str(error))
            record_retry()
            # Published with a confirm before the consumer acks, so a broker hiccup between
            # the two redelivers the command instead of losing it (#524). A rejection
            # dead-lettered it at-most-once.
            retry = json.dumps({**envelope, 'attempt': attempt + 1}).encode()
            await self._broker.publish(DEFAULT_EXCHANGE, RETRY_LADDER[attempt - 1], retry)
            return True
        # A permanently-failed download (blocked/private/unsupported URL) is an
        # expected user outcome already answered with a friendly reply, not an
        # incident — log it below Sentry's error capture. A non-download error
        # exhausting the full ladder is a real outage and stays at error level.
        log = logger.warning if isinstance(error, DownloadError) else logger.error
        log('command_retries_exhausted', attempts=attempt, error=str(error))
        record_dlq()
        await self._broker.publish(DEFAULT_EXCHANGE, self._dlq_queue, json.dumps(envelope).encode())
        return False

    @classmethod
    def _max_attempts(cls, error: ExternalServiceError) -> int:
        # yt-dlp failures are usually permanent, so they skip the multi-minute ladder.
        return cls.DOWNLOAD_MAX_ATTEMPTS if isinstance(error, DownloadError) else cls.MAX_ATTEMPTS
