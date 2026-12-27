"""Where a command's replies go and how they open, by the flags every command takes."""

from dataclasses import replace

from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import Flag, ParsedCommand
from bot.domain.models.contents.message import BotMessage, MediaContent


def apply_flags(
    data: CommandData,
    parsed: ParsedCommand,
    messages: list[BotMessage],
    *,
    status_keeps_chat: bool,
) -> list[BotMessage]:
    if Flag.STATUS not in parsed.flags:
        return [_to_chat(data, parsed, message) for message in messages]
    if not status_keeps_chat:
        return [_to_status(message) for message in messages]
    # A text reply, such as a search that found nothing, belongs in the chat alone.
    media = [message for message in messages if isinstance(message.content, MediaContent)]
    statuses = [_to_status(message) for message in media]
    return [*(_to_chat(data, parsed, message) for message in messages), *statuses]


def _to_chat(data: CommandData, parsed: ParsedCommand, message: BotMessage) -> BotMessage:
    if Flag.DM in parsed.flags and data.participant:
        message.jid = data.participant
    if Flag.SHOW in parsed.flags and isinstance(message.content, MediaContent):
        message.content.view_once = False
    return message


# A copy, so the chat copy keeps its own view-once. Both share the media itself.
def _to_status(message: BotMessage) -> BotMessage:
    status = replace(message, content=replace(message.content), group_status=True)
    if isinstance(status.content, MediaContent):
        status.content.view_once = False
    return status
