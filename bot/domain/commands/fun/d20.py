import random

from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import Category, CommandConfig, ParsedCommand, Platform
from bot.domain.models.contents.message import BotMessage


class D20Command(Command):
    DICE_SIDES = 20

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='d20',
            category=Category.RANDOM,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Role um dado de vinte dimensões.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        d20 = random.randint(1, self.DICE_SIDES)
        return [Reply.to(data).text(f'Aqui está sua rolada: {d20} 🎲')]
