import random

import structlog

from bot.data.games.clash_royale import RARITY_EMOJIS, TYPE_EMOJIS
from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.commands.games.card_booster import BoosterConfig, CardItem, booster_reply
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import Category, CommandConfig, Flag, ParsedCommand, Platform
from bot.domain.models.contents.message import BotMessage
from bot.domain.shared.transient_errors import is_transient
from bot.ports.outside.http_port import HttpPort

logger = structlog.get_logger()

DECK_SIZE = 8
DECK_COLUMNS = 4


class ClashRoyaleCommand(Command):
    CARDS_URL = 'https://royaleapi.github.io/cr-api-data/json/cards.json'
    ASSETS_BASE = 'https://raw.githubusercontent.com/RoyaleAPI/cr-api-assets/master/cards/'
    BOOSTER_CONFIG = BoosterConfig(
        count=DECK_SIZE, columns=DECK_COLUMNS, cell_width=250, cell_height=330
    )

    def __init__(self, http: HttpPort) -> None:
        super().__init__()
        self._http = http

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='cr',
            aliases=['clashroyale'],
            flags=['deck', Flag.SHOW, Flag.DM],
            category=Category.RANDOM,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Receba uma carta aleatória de Clash Royale.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        if 'deck' in parsed.flags:
            return await booster_reply(
                data,
                self._http,
                self._fetch_booster_items,
                config=self.BOOSTER_CONFIG,
                upstream=self.config.name,
            )

        try:
            response = await self._http.get(self.CARDS_URL)
            response.raise_for_status()
            cards = response.json()
            card = random.choice(cards)

            image_url = f'{self.ASSETS_BASE}{card["key"]}.png'
            rarity_emoji = RARITY_EMOJIS.get(card['rarity'], '❓')
            type_emoji = TYPE_EMOJIS.get(card['type'], '❓')

            stats = (
                f'⚡ {card["elixir"]}   {type_emoji} {card["type"]}'
                f'   {rarity_emoji} {card["rarity"]}'
            )
            lines = [
                f'*{card["name"]}*',
                '',
                stats,
                f'🏟️ Arena {card["arena"]}',
                '',
                f'> {card["description"]}',
            ]

            return [Reply.to(data).image(image_url, '\n'.join(lines))]
        except Exception as error:
            if is_transient(error):
                raise
            logger.exception('upstream_failed', upstream='royaleapi')
            return [
                Reply.to(data).text(
                    'Erro ao buscar carta de Clash Royale. Tente novamente mais tarde! ⚔️'
                )
            ]

    async def _fetch_booster_items(self) -> list[CardItem]:
        response = await self._http.get(self.CARDS_URL)
        response.raise_for_status()
        cards = response.json()
        chosen = random.sample(cards, min(DECK_SIZE, len(cards)))
        return [
            CardItem(
                image_url=f'{self.ASSETS_BASE}{card["key"]}.png',
                label=(
                    f'{card["name"]} {RARITY_EMOJIS.get(card["rarity"], "❓")} ⚡{card["elixir"]}'
                ),
            )
            for card in chosen
        ]
