from typing import Any

from bot.domain.commands.base import Command, CommandScope
from bot.infrastructure.metrics import record_rejection


def nsfw_channel_rejection(command: Command, channel: Any) -> str | None:
    """Why an NSFW command can't run in this channel. A DM has no nsfw flag and allows it."""
    config = command.config
    if config.scope != CommandScope.NSFW or getattr(channel, 'nsfw', True):
        return None
    record_rejection('nsfw_channel', config.name, config.scope)
    return 'Este comando so pode ser usado em canais NSFW.'
