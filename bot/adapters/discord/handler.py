import re

import discord
import structlog

from bot.adapters.discord.renderer import DiscordReply, DiscordResponseRenderer
from bot.application.bot_core import BotCore
from bot.application.command_gate import CommandGate
from bot.application.command_registry import CommandRegistry
from bot.application.config_service import ConfigService
from bot.application.message_preprocess import preprocess_messages
from bot.domain.commands.base import Command, CommandConfig, CommandScope, OptionDef, Platform
from bot.domain.exceptions import BotError
from bot.domain.models.command_data import CommandData
from bot.domain.services.dev_list import DevListService
from bot.infrastructure.cached_config_store import CachedConfigStore
from bot.infrastructure.command_trail import CommandTrail
from bot.infrastructure.metrics import record_rejection
from bot.ports.discord_port import DiscordPort

logger = structlog.get_logger()


class DiscordInteractionHandler:
    COMMAND_PREFIX = ','
    ERROR_MESSAGE = 'Ocorreu um erro ao executar o comando.'
    EMPTY_MESSAGE = 'Sem resposta do bot.'

    def __init__(
        self,
        core: BotCore,
        renderer: DiscordResponseRenderer | None = None,
        config_service: ConfigService | None = None,
        dev_list: DevListService | None = None,
    ) -> None:
        self._executions = core.executions
        self._renderer = renderer or DiscordResponseRenderer()
        self._config = config_service or ConfigService(CachedConfigStore.instance())
        self._gate = CommandGate(dev_list or DevListService(), self._config)
        self._name_map: dict[str, str] = {}

    def register_name(self, discord_name: str, registry_text: str) -> None:
        self._name_map[discord_name] = registry_text

    async def handle(self, port: DiscordPort, interaction: discord.Interaction, **kwargs) -> None:
        command_name = interaction.command.name if interaction.command else None
        if command_name is None:
            return

        text = self._build_command_text(command_name, kwargs)
        strategy = CommandRegistry.instance().get_strategy(text)

        if strategy is None:
            await port.send_message('Comando nao reconhecido.')
            return

        if strategy.config.group_only and interaction.guild_id is None:
            await port.send_message('Esse comando so funciona em servidores.')
            return

        await port.defer()

        if await self._check_nsfw(port, strategy, interaction):
            return

        data = self._build_command_data(interaction, text)
        rejection = await self._gate.rejection_text(strategy, data)
        # An empty rejection is a blocked member, who gets no reply at all.
        if rejection:
            await port.send_followup(rejection)
        if rejection is not None:
            return
        await self._run_and_reply(port, strategy, data, command_name)

    @staticmethod
    async def _check_nsfw(port: DiscordPort, strategy, interaction: discord.Interaction) -> bool:
        if strategy.config.scope != CommandScope.NSFW:
            return False
        channel = interaction.channel
        if channel is not None and not getattr(channel, 'nsfw', True):
            record_rejection('nsfw_channel', strategy.config.name, strategy.config.scope)
            await port.send_followup('Este comando so pode ser usado em canais NSFW.')
            return True
        return False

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
        registry_prefix = self._name_map.get(command_name, f'{self.COMMAND_PREFIX}{command_name}')
        parts = [registry_prefix]
        name = registry_prefix.lstrip(', ')
        strategy = CommandRegistry.instance().get_by_name(name)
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
        permissions = member.guild_permissions
        return permissions.administrator or permissions.manage_guild
