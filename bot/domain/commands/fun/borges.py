from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import Category, CommandConfig, ParsedCommand, Platform
from bot.domain.models.contents.message import BotMessage
from bot.ports.storage.counter_port import CounterPort


class BorgesCommand(Command):
    def __init__(self, nargas_counter: CounterPort) -> None:
        super().__init__()
        self._counter = nargas_counter

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='borges',
            category=Category.OTHER,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Descubra quantos nargas o Borges já fumou.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        nargas = await self._counter.increment(data.message_id)
        return [Reply.to(data).text(f'Borges já fumou {nargas} nargas 🚬')]
