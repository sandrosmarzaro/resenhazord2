from pathlib import Path

from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import (
    ArgType,
    Category,
    CommandConfig,
    CommandScope,
    ParsedCommand,
)
from bot.domain.models.contents.media_source import held
from bot.domain.models.contents.message import BotMessage
from bot.domain.models.contents.video_content import VideoContent
from bot.domain.models.media.download_target import DownloadTarget
from bot.domain.services.adult.redgifs import RedGifs
from bot.domain.shared.jid import strip_jid


class FuckCommand(Command):
    TAG = 'Sex'

    def __init__(self, redgifs: RedGifs, *, spool: Path | None = None) -> None:
        super().__init__()
        self._redgifs = redgifs
        # Where downloads land when the platform takes reply media from disk (#437, #462).
        self._spool = spool

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='fuck',
            args=ArgType.REQUIRED,
            args_pattern=r'^@\d+\s*$',
            args_label='@número',
            group_only=True,
            category=Category.GROUP,
            scope=CommandScope.NSFW,
        )

    @property
    def menu_description(self) -> str:
        return 'Marca alguém e recebe um conteúdo adulto (18+).'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        sender = data.participant or data.sender_jid
        sender_phone = strip_jid(sender)

        mentioned = data.mentioned_jids[0] if data.mentioned_jids else ''
        mentioned_phone = strip_jid(mentioned)

        media = await self._redgifs.random_media(self.TAG, video_only=True)
        target = DownloadTarget.for_reply(self._spool, data.reply_media_max_bytes)
        video = await self._redgifs.download(media.url, target)

        return [
            Reply.to(data).send(
                VideoContent(
                    held(video),
                    f'@{sender_phone} está fudendo @{mentioned_phone} 😩',
                    mentions=[sender, mentioned],
                )
            )
        ]
