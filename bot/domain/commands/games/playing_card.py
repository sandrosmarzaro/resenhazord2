from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import Category, CommandConfig, Flag, ParsedCommand, Platform
from bot.domain.models.contents.message import BotMessage
from bot.ports.outside.http_port import HttpPort


class PlayingCardCommand(Command):
    def __init__(self, http: HttpPort) -> None:
        super().__init__()
        self._http = http

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='carta',
            aliases=['card'],
            flags=[Flag.SHOW, Flag.DM],
            category=Category.RANDOM,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Receba uma carta de baralho aleatória.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        url = 'https://deckofcardsapi.com/api/deck/new/draw/?count=1'
        response = await self._http.get(url)
        response.raise_for_status()
        card = response.json()['cards'][0]
        return [Reply.to(data).image(card['image'], 'Era essa sua carta? 😏')]
