import asyncio
from datetime import timedelta
from typing import ClassVar
from uuid import UUID, uuid4

import structlog
from sqlalchemy.exc import SQLAlchemyError

from bot.application.chats.chat_settings import UnknownCommandError
from bot.domain.models.agent.curation_item import CurationItem, CurationSource
from bot.domain.models.agent.retrieved_example import RetrievedExample
from bot.domain.models.command.config import CommandScope
from bot.domain.services.config.togglable_commands import TogglableCommands
from bot.domain.shared.command_registry import CommandRegistry
from bot.ports.agent.example_index_port import ExampleIndexError, ExampleIndexPort
from bot.ports.storage.curation_port import CurationInboxPort, CurationVerdictsPort

logger = structlog.get_logger()


class Curation:
    """What members suggest and the owner approves as the agent's examples."""

    RETENTION_DAYS: ClassVar[int] = 30
    SWEEP_SECONDS: ClassVar[int] = 86_400

    def __init__(
        self,
        inbox: CurationInboxPort,
        verdicts: CurationVerdictsPort,
        registry: CommandRegistry,
        index: ExampleIndexPort | None,
    ) -> None:
        self.inbox = inbox
        self.verdicts = verdicts
        self.commands = TogglableCommands(registry)
        self._registry = registry
        self._index = index

    async def suggest(self, text: str, command: str) -> None:
        pair = (text, self._runnable(command))
        item = CurationItem.of_today(uuid4(), CurationSource.SUGGESTION, pair, None)
        # Nothing is left of a text that is only a mention.
        if item.text:
            await self.inbox.add(item)

    async def approve(self, item_id: UUID, correction: str | None) -> bool:
        async def publish(item: CurationItem) -> str:
            # The user already said the denied command was wrong.
            if correction is None and item.source is CurationSource.DENIED:
                raise UnknownCommandError(item.command)
            command = self._runnable(correction or item.command)
            if self._index is None:
                raise ExampleIndexError
            await self._index.add(RetrievedExample(item.text, command))
            return command

        return await self.verdicts.approve(item_id, publish)

    async def run(self) -> None:
        while True:
            try:
                kept_since = CurationItem.today() - timedelta(days=self.RETENTION_DAYS)
                await self.inbox.expire(kept_since)
            except (SQLAlchemyError, OSError) as error:
                logger.warning('curation_sweep_failed', error=type(error).__name__)
            await asyncio.sleep(self.SWEEP_SECONDS)

    def _runnable(self, command: str) -> str:
        """The command as the chat would send it, if the agent may pick it."""
        spelled = f',{" ".join(command.split()).lstrip(",/ ")}'
        found = self._registry.get_strategy(spelled)
        if found is None or found.config.private or found.config.scope is CommandScope.DISABLED:
            raise UnknownCommandError(command)
        return spelled
