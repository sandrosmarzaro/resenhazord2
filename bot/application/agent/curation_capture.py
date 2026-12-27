import asyncio
import hashlib
import hmac
from uuid import UUID, uuid4

import structlog
from sqlalchemy.exc import SQLAlchemyError

from bot.domain.models.agent.agent_decision import AgentDecision
from bot.domain.models.agent.conversation import Conversation
from bot.domain.models.agent.curation_item import CurationItem, CurationSource
from bot.domain.models.command.command_data import CommandData
from bot.infrastructure.agent.curation_store import SqlCurationStore

logger = structlog.get_logger()


class CurationCapture:
    """Keeps the agent's uncertain and denied mappings for the owner to look at."""

    def __init__(self, store: SqlCurationStore, secret: bytes) -> None:
        self._store = store
        self._secret = secret
        # The loop keeps only a weak reference to a task.
        self._saving: set[asyncio.Task[None]] = set()

    def proposed(self, data: CommandData, decision: AgentDecision) -> str:
        """The id to name the proposal by, if the answer is a denial."""
        item_id = self._item_id(data)
        pair = (data.text, decision.command)
        self._keep(
            CurationItem.of_today(item_id, CurationSource.LOW_CONFIDENCE, pair, decision.confidence)
        )
        return str(item_id)

    def denied(self, conversation: Conversation) -> None:
        # Empty in a proposal made before this version.
        item_id = UUID(conversation.curation_id) if conversation.curation_id else uuid4()
        pair = (conversation.request, conversation.proposed_command)
        self._keep(CurationItem.of_today(item_id, CurationSource.DENIED, pair, None))

    def _item_id(self, data: CommandData) -> UUID:
        if not data.message_id:
            return uuid4()
        # The same for a redelivery (ADR 0001). Keyed, so nobody can test it against a chat.
        message = f'curation:{data.platform}:{data.jid}:{data.message_id}'.encode()
        return UUID(bytes=hmac.digest(self._secret, message, hashlib.sha256)[:16])

    def _keep(self, item: CurationItem) -> None:
        # In the background, so the reply never waits for it.
        if not item.text:
            return
        task = asyncio.create_task(self._save(item))
        self._saving.add(task)
        task.add_done_callback(self._saving.discard)

    async def _save(self, item: CurationItem) -> None:
        try:
            await self._store.add(item)
        except (SQLAlchemyError, OSError) as error:
            logger.warning('curation_not_captured', source=item.source, error=type(error).__name__)
