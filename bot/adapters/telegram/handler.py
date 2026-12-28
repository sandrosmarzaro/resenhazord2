import html
from typing import ClassVar

import structlog
from telegram import Chat, Message, MessageEntity, Update, User
from telegram.constants import ChatType, MessageEntityType

from bot.adapters.telegram.agent_router import (
    TelegramAgentRouter,
    acknowledge,
    is_agent_mention,
)
from bot.adapters.telegram.typing_loop import TypingLoop
from bot.application.commands.bot_core import BotCore
from bot.application.commands.command_gate import CommandGate
from bot.domain.commands.base import Command
from bot.domain.constants import COMMAND_PREFIX
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import CommandScope, Platform
from bot.infrastructure.mongo.dev_list_store import MongoDevCheck
from bot.ports.platform.telegram_port import TelegramKind, TelegramOutbound, TelegramPort

logger = structlog.get_logger()


class TelegramUpdateHandler:
    GROUP_CHAT_TYPES: ClassVar[frozenset[str]] = frozenset({ChatType.GROUP, ChatType.SUPERGROUP})
    UNKNOWN_COMMAND_MESSAGE: ClassVar[str] = 'Comando nao reconhecido.'
    GROUP_ONLY_MESSAGE: ClassVar[str] = 'Esse comando so funciona em grupos.'
    # The cloud Bot API's fixed upload limit: sendVideo answers 400 above 50 MB.
    UPLOAD_MAX_BYTES: ClassVar[int] = 50 * 1000 * 1000

    def __init__(
        self,
        bot_username: str,
        router: TelegramAgentRouter,
        core: BotCore,
        dev_list: MongoDevCheck | None = None,
    ) -> None:
        self._bot_username = bot_username.lower()
        self._router = router
        self._registry = core.registry
        self._gate = CommandGate(dev_list or MongoDevCheck(), core.config)
        self._name_map: dict[str, str] = {}

    def register_name(self, telegram_name: str, registry_text: str) -> None:
        self._name_map[telegram_name] = registry_text

    async def handle(self, port: TelegramPort, update: Update) -> None:
        message = update.effective_message
        chat = update.effective_chat
        user = update.effective_user
        if message is None or chat is None or user is None or message.text is None:
            return

        command_name = self._extract_command_name(message)
        if command_name is None:
            await self._maybe_route_agent(port, message, chat, user)
            return

        text = self._build_command_text(command_name, message)
        strategy = self._registry.get_strategy(text)
        if strategy is None:
            await self._reply_text(port, chat.id, self.UNKNOWN_COMMAND_MESSAGE)
            return

        if strategy.config.group_only and chat.type not in self.GROUP_CHAT_TYPES:
            await self._reply_text(port, chat.id, self.GROUP_ONLY_MESSAGE)
            return

        is_admin = await self._resolve_admin(port, strategy, chat, user)
        data = self._build_command_data(message, chat, user, text, is_admin=is_admin)
        if not await self._admit(port, strategy, data, chat.id):
            return

        await acknowledge(port, chat.id, message.message_id)
        async with TypingLoop.keep_typing(port, chat.id):
            await self._router.run_and_reply(port, strategy, data, chat.id, command_name)

    async def _admit(
        self, port: TelegramPort, strategy: Command, data: CommandData, chat_id: int
    ) -> bool:
        rejection = await self._gate.rejection_text(strategy, data)
        # An empty rejection is a blocked member, who gets no reply at all.
        if rejection:
            await self._reply_text(port, chat_id, rejection)
        return rejection is None

    async def _resolve_admin(
        self, port: TelegramPort, strategy: Command, chat: Chat, user: User
    ) -> bool | None:
        if strategy.config.scope != CommandScope.ADMIN:
            return None
        if chat.type not in self.GROUP_CHAT_TYPES:
            return None
        return await port.members.is_admin(chat.id, user.id)

    async def _maybe_route_agent(
        self,
        port: TelegramPort,
        message: Message,
        chat: Chat,
        user: User,
    ) -> None:
        is_dm = chat.type == ChatType.PRIVATE
        if not (is_dm or is_agent_mention(message, self._bot_username)):
            return
        data = self._build_command_data(message, chat, user, message.text or '')
        refusal = await self._gate.agent_rejection(data)
        if refusal:
            await self._reply_text(port, chat.id, refusal)
        if refusal is not None:
            return
        await self._router.route(port, message, chat, data)

    def _extract_command_name(self, message: Message) -> str | None:
        entity = self._find_command_entity(message.entities)
        if entity is None or message.text is None:
            return None
        token = message.text[entity.offset : entity.offset + entity.length].lstrip('/')
        return self._strip_bot_mention(token)

    @staticmethod
    def _find_command_entity(entities: tuple[MessageEntity, ...]) -> MessageEntity | None:
        for entity in entities:
            is_command = entity.type == MessageEntityType.BOT_COMMAND  # zuban: ignore[unreachable]
            if is_command and entity.offset == 0:
                return entity
        return None

    def _strip_bot_mention(self, token: str) -> str:
        if '@' not in token:
            return token
        name, mention = token.split('@', 1)
        if self._bot_username and mention.lower() != self._bot_username:
            return token
        return name

    def _build_command_text(self, command_name: str, message: Message) -> str:
        base = self._name_map.get(command_name, f'{COMMAND_PREFIX}{command_name}')
        entity = self._find_command_entity(message.entities)
        rest = ''
        if entity is not None and message.text is not None:
            rest = message.text[entity.offset + entity.length :].strip()
        return f'{base} {rest}'.strip()

    @classmethod
    def _build_command_data(
        cls, message: Message, chat: Chat, user: User, text: str, *, is_admin: bool | None = None
    ) -> CommandData:
        quoted = message.reply_to_message
        return CommandData(
            text=text,
            jid=str(chat.id),
            sender_jid=str(user.id),
            message_id=str(message.message_id),
            quoted_message_id=str(quoted.message_id) if quoted else None,
            quoted_text=quoted.text if quoted else None,
            is_group=chat.type in cls.GROUP_CHAT_TYPES,
            push_name=user.full_name,
            platform=Platform.TELEGRAM,
            is_admin=is_admin,
            reply_media_max_bytes=cls.UPLOAD_MAX_BYTES,
        )

    @staticmethod
    async def _reply_text(port: TelegramPort, chat_id: int, text: str) -> None:
        await port.send(
            TelegramOutbound(
                kind=TelegramKind.TEXT, chat_id=chat_id, text=html.escape(text, quote=False)
            )
        )
