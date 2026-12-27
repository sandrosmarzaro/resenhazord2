from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import Category, CommandConfig, ParsedCommand, Platform
from bot.domain.models.contents.message import BotMessage
from bot.domain.services.outside.translator import Translator
from bot.ports.outside.http_port import HttpPort


class FactCommand(Command):
    def __init__(self, http: HttpPort, translator: Translator) -> None:
        super().__init__()
        self._http = http
        self._translator = translator

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='fato',
            aliases=['fact'],
            flags=['hoje'],
            category=Category.RANDOM,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Descubra um fato aleatório ou de hoje.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        rest_link = 'today' if 'hoje' in parsed.flags else 'random'
        url = f'https://uselessfacts.jsph.pl/api/v2/facts/{rest_link}'
        response = await self._http.get(url)
        response.raise_for_status()
        fact = response.json()
        text_pt = await self._translator.to_pt(fact['text'])
        return [Reply.to(data).text(f'FATO 🤓☝️\n{text_pt}')]
