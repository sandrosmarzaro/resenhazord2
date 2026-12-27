import html
from typing import ClassVar

import structlog
from telegram import Chat, Message
from telegram.error import Forbidden

from bot.adapters.telegram.renderer import TelegramResponseRenderer
from bot.adapters.telegram.typing_loop import TypingLoop
from bot.application.commands.bot_core import BotCore
from bot.application.commands.command_gate import CommandGate
from bot.application.commands.message_preprocess import preprocess_for_telegram
from bot.data.agent.agent_replies import CLARIFY_PREFIX, SUGGEST_PREFIX
from bot.domain.commands.base import Command
from bot.domain.exceptions import BotError
from bot.domain.models.command.command_data import CommandData
from bot.infrastructure.bug_report.command_trail import CommandTrail
from bot.infrastructure.mongo.dev_list_store import MongoDevList
from bot.ports.platform.telegram_port import TelegramKind, TelegramOutbound, TelegramPort

logger = structlog.get_logger()


class TelegramAgentRouter:
    UNKNOWN_COMMAND_MESSAGE: ClassVar[str] = 'Comando nao reconhecido.'
    GENERIC_ERROR_MESSAGE: ClassVar[str] = 'Ocorreu um erro ao executar o comando.'
    EMPTY_REPLY_MESSAGE: ClassVar[str] = 'Sem resposta do bot.'
    START_FIRST_MESSAGE: ClassVar[str] = (
        'Não consigo te chamar no privado. Me manda um /start lá e tenta de novo. 📬'
    )
    ACK_REACTION: ClassVar[str] = '\U0001f44d'
    _CLARIFY_PREFIX: ClassVar[str] = CLARIFY_PREFIX
    _SUGGEST_PREFIX: ClassVar[str] = SUGGEST_PREFIX

    def __init__(
        self,
        renderer: TelegramResponseRenderer,
        core: BotCore,
        dev_list: MongoDevList | None = None,
    ) -> None:
        self._renderer = renderer
        self._agent = core.agent
        self._registry = core.registry
        self._executions = core.executions
        self._gate = CommandGate(dev_list or MongoDevList(), core.config)

    async def route(
        self,
        port: TelegramPort,
        message: Message,
        chat: Chat,
        data: CommandData,
    ) -> None:
        await self.safe_react(port, chat.id, message.message_id)
        async with TypingLoop.keep_typing(port, chat.id):
            result = await self._run_agent(port, chat.id, data)
            if result is None:
                return
            if result.text.startswith(self._CLARIFY_PREFIX):
                clarify_text = result.text[len(self._CLARIFY_PREFIX) :].strip()
                await self._reply_text(port, chat.id, clarify_text)
                return
            if result.text.startswith(self._SUGGEST_PREFIX):
                suggest_text = result.text[len(self._SUGGEST_PREFIX) :].strip()
                await self._reply_text(port, chat.id, suggest_text)
                return
            strategy = self._registry.get_strategy(result.text)
            if strategy is None:
                await self._reply_text(port, chat.id, self.UNKNOWN_COMMAND_MESSAGE)
                return
            # The agent's pick passes the same checks as a typed command. An empty
            # rejection is a blocked member, who gets no reply at all.
            rejection = await self._gate.rejection_text(strategy, result)
            if rejection:
                await self._reply_text(port, chat.id, rejection)
            if rejection is None:
                await self.run_and_reply(port, strategy, result, chat.id, result.text)

    async def run_and_reply(
        self,
        port: TelegramPort,
        strategy: Command,
        data: CommandData,
        chat_id: int,
        command_name: str,
    ) -> None:
        # The trail spans the run and every reply, so the record is stored under the
        # ids of the messages a dev can later answer with /bug.
        async with CommandTrail.open(data, self._executions):
            try:
                messages = await strategy.run(data)
            except BotError as error:
                await self._reply_text(port, chat_id, error.user_message)
                return
            except Exception:
                logger.exception('telegram_command_error', command=command_name)
                await self._reply_text(port, chat_id, self.GENERIC_ERROR_MESSAGE)
                return

            if not messages:
                await self._reply_text(port, chat_id, self.EMPTY_REPLY_MESSAGE)
                return

            if strategy.config.private:
                await self._send_in_private(port, messages, data, command_name)
                return
            await self._send_messages(port, messages, chat_id, command_name)

    @classmethod
    async def safe_react(cls, port: TelegramPort, chat_id: int, message_id: int) -> None:
        try:
            await port.react(chat_id, message_id, cls.ACK_REACTION)
        except Exception:
            logger.exception('telegram_react_failed', chat_id=chat_id, message_id=message_id)

    async def _run_agent(
        self, port: TelegramPort, chat_id: int, data: CommandData
    ) -> CommandData | None:
        try:
            return await self._agent.run(data)
        except Exception:
            logger.exception('telegram_agent_error')
            await self._reply_text(port, chat_id, self.GENERIC_ERROR_MESSAGE)
            return None

    async def _send_in_private(
        self, port: TelegramPort, messages: list, data: CommandData, command_name: str
    ) -> None:
        person, chat_id = int(data.sender_jid), int(data.jid)
        prepared = await preprocess_for_telegram(messages)
        for outbound in self._renderer.render_many(prepared, person):
            try:
                await port.send(outbound)
            except Forbidden:
                # Telegram only lets a bot write to someone who has started it.
                await self._reply_text(port, chat_id, self.START_FIRST_MESSAGE)
                return
            except Exception:
                logger.exception('telegram_send_failed', command=command_name)
                await self._reply_text(port, chat_id, self.GENERIC_ERROR_MESSAGE)
                return

    async def _send_messages(
        self,
        port: TelegramPort,
        messages: list,
        chat_id: int,
        command_name: str,
    ) -> None:
        prepared = await preprocess_for_telegram(messages)
        for outbound in self._renderer.render_many(prepared, chat_id):
            try:
                message_id = await port.send(outbound)
            except Exception:
                logger.exception('telegram_send_failed', command=command_name)
                await self._reply_text(port, chat_id, self.GENERIC_ERROR_MESSAGE)
                return
            CommandTrail.remember(message_id, outbound.text or outbound.kind)

    @staticmethod
    async def _reply_text(port: TelegramPort, chat_id: int, text: str) -> None:
        message_id = await port.send(
            TelegramOutbound(
                kind=TelegramKind.TEXT, chat_id=chat_id, text=html.escape(text, quote=False)
            )
        )
        CommandTrail.remember(message_id, text)

    @staticmethod
    def is_agent_mention(message: Message, bot_username: str) -> bool:
        if not message.text or not bot_username:
            return False
        return f'@{bot_username}' in message.text.lower()
