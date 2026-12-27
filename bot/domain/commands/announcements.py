from typing import ClassVar

from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Category, Command, CommandConfig, ParsedCommand, Platform
from bot.domain.models.command_data import CommandData
from bot.domain.models.message import BotMessage


class AnnouncementsCommand(Command):
    """Turning it off in a group is what keeps the bot's announcements out of it."""

    _TEXT: ClassVar[str] = (
        '📢 De vez em quando eu aviso os grupos sobre novidades e manutenção.\n\n'
        '> Um admin desliga com *,config off avisos*'
    )

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(name='avisos', category=Category.OTHER, platforms=[Platform.ALL])

    @property
    def menu_description(self) -> str:
        return 'Veja como receber ou desligar os avisos de novidades e manutenção do bot.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        return [Reply.to(data).text(self._TEXT)]
