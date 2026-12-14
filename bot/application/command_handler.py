from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

import structlog

from bot.application.agent_routing import AgentRouting
from bot.application.command_gate import CommandGate
from bot.application.command_registry import CommandRegistry
from bot.application.command_text import CommandText
from bot.application.config_service import ConfigService
from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.exceptions import ExternalServiceError
from bot.domain.models.command_data import CommandData
from bot.domain.models.message import BotMessage
from bot.domain.services.dev_list import DevListService
from bot.infrastructure.cached_config_store import CachedConfigStore
from bot.settings import Settings

if TYPE_CHECKING:
    from bot.application.throttled_agent import ThrottledAgent

logger = structlog.get_logger()


class CommandHandler:
    def __init__(
        self,
        registry: CommandRegistry,
        agent: ThrottledAgent,
        dev_list: DevListService | None = None,
        config_service: ConfigService | None = None,
    ) -> None:
        self._registry = registry
        self._gate = CommandGate(
            dev_list or DevListService(),
            config_service or ConfigService(CachedConfigStore.instance()),
        )
        settings = Settings()
        self._agent_routing = AgentRouting(
            registry,
            agent,
            (settings.resenhazord2_jid, settings.resenha_jid, settings.resenhazord2_lid),
        )

    async def handle(
        self,
        data: CommandData,
        *,
        on_match: Callable[[Command, CommandData], Awaitable[None]] | None = None,
    ) -> list[BotMessage] | None:
        logger.debug('handle_raw', text=repr(data.text))

        if self._agent_routing.should_route(data):
            mapped = await self._map_by_agent(data)
            if mapped is None:
                return None
            data = mapped

        repeat, data = CommandText.split_batch(data)
        logger.debug('handle_parsed', repeat=repeat, text=repr(data.text))

        if builtin := CommandText.builtin_reply(data):
            return builtin

        command = self._registry.get_strategy(data.text)
        logger.debug(
            'command_strategy_found',
            command=command.config.name if command else None,
            text=data.text,
        )
        if command is None:
            return None

        return await self._dispatch(command, data, repeat, on_match)

    async def _map_by_agent(self, data: CommandData) -> CommandData | None:
        if await self._gate.blocks_agent(data):
            return None
        logger.info('agent_routing', text=data.text)
        return await self._agent_routing.map(data)

    async def _dispatch(
        self,
        command: Command,
        data: CommandData,
        repeat: int,
        on_match: Callable[[Command, CommandData], Awaitable[None]] | None,
    ) -> list[BotMessage] | None:
        rejection, repeat = await self._gate.admit(command, data, repeat)
        if rejection is not None:
            return rejection

        # Only a command that will run reaches the hook, so a rejected ,dl never waits
        # for the consumer's exclusive lane.
        if on_match:
            await on_match(command, data)

        logger.debug('executing_command', batch=repeat if repeat > 1 else None)
        return await self._run_command(command, data, repeat)

    @staticmethod
    async def _run_command(
        command: Command,
        data: CommandData,
        repeat: int,
    ) -> list[BotMessage]:
        # An unexpected failure propagates unlogged: the consumer logs it once, with the
        # correlation id, and answers the user.
        messages: list[BotMessage] = []
        for done in range(repeat):
            try:
                messages.extend(await command.run(data))
            except ExternalServiceError as error:
                if not done:
                    raise
                # A retry replays the whole batch, so the iterations already done would
                # run again (a third removal for ,ban 2x). The batch ends here instead.
                logger.warning('batch_retry_skipped', done=done, error=str(error))
                return [*messages, Reply.to(data).text(error.user_message)]
        return messages
