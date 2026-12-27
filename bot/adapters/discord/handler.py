import re

import discord
import structlog

from bot.adapters.discord.member_standing import is_admin
from bot.adapters.discord.nsfw_channel import nsfw_channel_rejection
from bot.adapters.discord.renderer import DiscordReply, DiscordResponseRenderer
from bot.application.commands.bot_core import BotCore
from bot.application.commands.command_gate import CommandGate
from bot.application.commands.message_preprocess import preprocess_messages
from bot.domain.commands.base import Command
from bot.domain.constants import COMMAND_PREFIX
from bot.domain.exceptions import BotError
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import CommandConfig, OptionDef, Platform
from bot.infrastructure.bug_report.command_trail import CommandTrail
from bot.infrastructure.mongo.dev_list_store import MongoDevList
from bot.ports.platform.discord_port import DiscordPort

logger = structlog.get_logger()


class DiscordInteractionHandler:
    ERROR_MESSAGE = 'Ocorreu um erro ao executar o comando.'
    EMPTY_MESSAGE = 'Sem resposta do bot.'

    def __init__(
        self,
        core: BotCore,
        renderer: DiscordResponseRenderer | None = None,
        dev_list: MongoDevList | None = None,
    ) -> None:
        self._registry = core.registry
        self._executions = core.executions
        self._renderer = renderer or DiscordResponseRenderer()
        self._gate = CommandGate(dev_list or MongoDevList(), core.config)
        self._name_map: dict[str, str] = {}

    def register_name(self, discord_name: str, registry_text: str) -> None:
        self._name_map[discord_name] = registry_text

    async def handle(self, port: DiscordPort, interaction: discord.Interaction, **kwargs) -> None:
        command_name = interaction.command.name if interaction.command else None
        if command_name is None:
            return

        text = self._build_command_text(command_name, kwargs)
        strategy = self._registry.get_strategy(text)

        if strategy is None:
            await port.send_message('Comando nao reconhecido.')
            return

        if strategy.config.group_only and interaction.guild_id is None:
            await port.send_message('Esse comando so funciona em servidores.')
            return

        await port.defer(ephemeral=strategy.config.private)

        if wrong_channel := nsfw_channel_rejection(strategy, interaction.channel):
            await port.send_followup(wrong_channel)
            return

        data = self._build_command_data(interaction, text)
        rejection = await self._gate.rejection_text(strategy, data)
        if rejection:
            await port.send_followup(rejection)
        # Empty is someone who gets no reply, such as a blocked member.
        if rejection == '':
            await port.dismiss()
        if rejection is not None:
            return
        await self._run_and_reply(port, strategy, data, command_name)

    async def _run_and_reply(self, port: DiscordPort, strategy, data, command_name: str) -> None:
        # The trail spans the run and every followup, so the record is stored under the
        # ids of the messages a dev can later point ,bug at.
        async with CommandTrail.open(data, self._executions):
            try:
                messages = await strategy.run(data)
            except BotError as e:
                await self._follow_up(port, DiscordReply(text=e.user_message))
                return
            except Exception:
                logger.exception('discord_command_error', command=command_name)
                await self._follow_up(port, DiscordReply(text=self.ERROR_MESSAGE))
                return

            if not messages:
                await self._follow_up(port, DiscordReply(text=self.EMPTY_MESSAGE))
                return

            messages = await preprocess_messages(messages)
            for reply in await self._renderer.render_many_async(messages):
                await self._follow_up(port, reply)

    @staticmethod
    async def _follow_up(port: DiscordPort, reply: DiscordReply) -> None:
        message_id = await port.send_followup(reply.text, embed=reply.embed, file=reply.file)
        embed_text = reply.embed.description if reply.embed else None
        CommandTrail.remember(message_id, reply.text or embed_text or 'file')

    def _build_command_text(self, command_name: str, kwargs: dict) -> str:
        registry_prefix = self._name_map.get(command_name, f'{COMMAND_PREFIX}{command_name}')
        parts = [registry_prefix]
        name = registry_prefix.lstrip(', ')
        strategy = self._registry.get_by_name(name)
        if strategy is not None:
            parts.extend(self._extract_text_parts(strategy, kwargs))
        return ' '.join(parts)

    @staticmethod
    def _extract_text_parts(strategy: Command, kwargs: dict) -> list[str]:
        config: CommandConfig = strategy.config
        option_names = {opt.name for opt in config.options}
        flag_names = set(config.flags)
        parts: list[str] = []

        for opt in config.options:
            value = kwargs.get(opt.name)
            if value is not None:
                parts.append(DiscordInteractionHandler._format_option(opt, value))

        parts.extend(flag for flag in config.flags if kwargs.get(flag) is True)

        if DiscordInteractionHandler._has_free_args(kwargs, option_names, flag_names):
            parts.append(str(kwargs['args']))

        return parts

    @staticmethod
    def _format_option(opt: OptionDef, value) -> str:
        val_str = str(value)
        if opt.pattern and not re.fullmatch(opt.pattern, val_str, re.IGNORECASE):
            return f'{opt.name}{val_str}'
        return val_str

    @staticmethod
    def _has_free_args(kwargs: dict, option_names: set[str], flag_names: set[str]) -> bool:
        return (
            'args' in kwargs
            and kwargs['args'] is not None
            and 'args' not in option_names
            and 'args' not in flag_names
        )

    @staticmethod
    def _build_command_data(interaction: discord.Interaction, text: str) -> CommandData:
        return CommandData(
            text=text,
            jid=str(interaction.channel_id),
            sender_jid=str(interaction.user.id),
            message_id=str(interaction.id),
            is_group=interaction.guild_id is not None,
            push_name=interaction.user.display_name,
            platform=Platform.DISCORD,
            is_admin=DiscordInteractionHandler._resolve_admin(interaction),
            # Discord's own limit for this interaction: the guild's, or the default in a DM.
            reply_media_max_bytes=interaction.filesize_limit,
        )

    @staticmethod
    def _resolve_admin(interaction: discord.Interaction) -> bool | None:
        member = interaction.user
        if interaction.guild_id is None or not isinstance(member, discord.Member):
            return None
        return is_admin(member)
