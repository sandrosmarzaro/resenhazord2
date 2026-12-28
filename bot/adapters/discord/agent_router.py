from dataclasses import replace
from typing import Any, ClassVar

import discord
import structlog

from bot.adapters.discord.nsfw_channel import nsfw_channel_rejection
from bot.adapters.discord.renderer import DiscordReply, DiscordResponseRenderer
from bot.application.commands.bot_core import BotCore
from bot.application.commands.command_gate import CommandGate
from bot.data.agent.agent_replies import CLARIFY_PREFIX, SUGGEST_PREFIX
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import Platform
from bot.infrastructure.mongo.dev_list_store import MongoDevCheck

logger = structlog.get_logger()


class DiscordAgentRouter:
    UNKNOWN_COMMAND: ClassVar[str] = 'Comando não reconhecido.'
    EMPTY_REPLY: ClassVar[str] = 'Sem resposta do comando.'
    PRIVATE_COMMAND: ClassVar[str] = 'Esse comando só funciona digitado com / 🔒'
    GENERIC_ERROR: ClassVar[str] = 'Erro ao processar comando.'
    EMPTY_TEXT_PLACEHOLDER: ClassVar[str] = '\u200b'
    _CLARIFY_PREFIX: ClassVar[str] = CLARIFY_PREFIX
    _SUGGEST_PREFIX: ClassVar[str] = SUGGEST_PREFIX

    def __init__(
        self,
        core: BotCore,
        renderer: DiscordResponseRenderer | None = None,
        dev_list: MongoDevCheck | None = None,
    ) -> None:
        self._agent = core.agent
        self._registry = core.registry
        self._renderer = renderer or DiscordResponseRenderer()
        self._gate = CommandGate(dev_list or MongoDevCheck(), core.config)

    async def handle_dm(self, message: discord.Message) -> None:
        await self._dispatch(message, self._dm_data(message))

    async def handle_mention(self, message: discord.Message) -> None:
        logger.info('discord_agent_mention', text=message.content)
        await self._dispatch(message, self._group_data(message))

    async def _dispatch(self, message: discord.Message, data: CommandData) -> None:
        try:
            if await self._admit(message, data):
                await self._run_pipeline(message, data)
        except Exception:
            logger.exception('discord_agent_error', dm=not data.is_group)
            await message.reply(self.GENERIC_ERROR)

    async def _admit(self, message: discord.Message, data: CommandData) -> bool:
        refusal = await self._gate.agent_rejection(data)
        if refusal:
            await message.reply(refusal)
        return refusal is None

    async def _run_pipeline(self, message: discord.Message, data: CommandData) -> None:
        result = await self._agent.run(data)

        if result.text.startswith(self._CLARIFY_PREFIX):
            await message.reply(
                result.text[len(self._CLARIFY_PREFIX) :].strip(),
                allowed_mentions=discord.AllowedMentions.none(),
            )
            return
        if result.text.startswith(self._SUGGEST_PREFIX):
            await message.reply(
                result.text[len(self._SUGGEST_PREFIX) :].strip(),
                allowed_mentions=discord.AllowedMentions.none(),
            )
            return

        strategy = self._registry.get_strategy(result.text)
        if strategy is None:
            await message.reply(self.UNKNOWN_COMMAND)
            return

        # This reply is public, and only a slash command can answer one person.
        if strategy.config.private:
            await message.reply(self.PRIVATE_COMMAND)
            return

        command_data = replace(data, text=result.text)
        # The agent's pick passes the same checks as a slash command.
        rejection = nsfw_channel_rejection(strategy, message.channel)
        if rejection is None:
            rejection = await self._gate.rejection_text(strategy, command_data)
        # An empty rejection is a blocked member, who gets no reply at all.
        if rejection:
            await message.reply(rejection)
        if rejection is not None:
            return
        messages = await strategy.run(command_data)

        if not messages:
            await message.reply(self.EMPTY_REPLY)
            return

        for outbound in messages:
            reply = await self._renderer.render_async(outbound)
            await self._send_reply(message, reply)

    async def _send_reply(self, message: discord.Message, reply: DiscordReply) -> None:
        kwargs: dict[str, Any] = {}
        if reply.file is not None:
            kwargs['file'] = reply.file
        if reply.embed is not None:
            kwargs['embed'] = reply.embed
        await message.reply(
            reply.text or self.EMPTY_TEXT_PLACEHOLDER,
            allowed_mentions=discord.AllowedMentions.none(),
            **kwargs,
        )

    @staticmethod
    def _dm_data(message: discord.Message) -> CommandData:
        return CommandData(
            text=message.content,
            jid=str(message.channel.id),
            sender_jid=str(message.author.id),
            is_group=False,
            platform=Platform.DISCORD,
            reply_media_max_bytes=DiscordAgentRouter._upload_limit(message),
        )

    @staticmethod
    def _group_data(message: discord.Message) -> CommandData:
        return CommandData(
            text=message.content,
            jid=str(message.channel.id),
            sender_jid=str(message.author.id),
            is_group=True,
            platform=Platform.DISCORD,
            reply_media_max_bytes=DiscordAgentRouter._upload_limit(message),
        )

    @staticmethod
    def _upload_limit(message: discord.Message) -> int:
        # A DM has no guild, so Discord's default limit applies there.
        guild = message.guild
        return guild.filesize_limit if guild else discord.utils.DEFAULT_FILE_SIZE_LIMIT_BYTES
