from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import (
    Category,
    CommandConfig,
    CommandScope,
    Flag,
    ParsedCommand,
    Platform,
)
from bot.domain.models.contents.message import BotMessage
from bot.domain.services.adult.rule34_images import Rule34Images


class Rule34Command(Command):
    def __init__(self, rule34_images: Rule34Images) -> None:
        super().__init__()
        self._rule34_images = rule34_images

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='rule 34',
            aliases=['rule34', 'rule_34', 'r34'],
            flags=[Flag.SHOW, Flag.DM],
            category=Category.RANDOM,
            scope=CommandScope.NSFW,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Recebe uma imagem aleatória da Rule 34 (18+).'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        image = await self._rule34_images.fetch()
        return [Reply.to(data).image(image, 'Aqui está a imagem que você pediu 🤗')]
