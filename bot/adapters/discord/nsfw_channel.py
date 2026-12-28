from typing import Any

import discord

from bot.application.commands.rejection_metrics import record_rejection
from bot.domain.commands.base import Command
from bot.domain.models.command.config import CommandScope


def nsfw_channel_rejection(command: Command, channel: Any) -> str | None:
    """Why an NSFW command can't run in this channel. Private chats allow it."""
    config = command.config
    if config.scope != CommandScope.NSFW or _allows_nsfw(channel):
        return None
    record_rejection('nsfw_channel', config.name, config.scope)
    return 'Este comando so pode ser usado em canais NSFW.'


def _allows_nsfw(channel: Any) -> bool:
    if isinstance(channel, discord.DMChannel | discord.GroupChannel):
        return True
    # A thread has only the method, which asks its parent. A channel without it is refused.
    is_nsfw = getattr(channel, 'is_nsfw', None)
    return is_nsfw is not None and is_nsfw()
