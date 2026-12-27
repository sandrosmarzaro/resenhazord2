import random

import structlog

from bot.data.info.car_brands import FIPE_BRANDS
from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import Category, CommandConfig, ParsedCommand, Platform
from bot.domain.models.contents.message import BotMessage
from bot.domain.services.car.fipe_client import FipeClient
from bot.domain.shared.transient_errors import is_transient

logger = structlog.get_logger()


class FipeCommand(Command):
    MAX_YEAR_RETRIES = 3
    MAX_VALID_YEAR = 2030

    def __init__(self, fipe_client: FipeClient) -> None:
        super().__init__()
        self._fipe_client = fipe_client

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='fipe',
            category=Category.RANDOM,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Consulte o preço FIPE de um carro aleatório.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        try:
            brand = random.choice(FIPE_BRANDS)
            model = random.choice(await self._fipe_client.models(brand.fipe_code))
            years = await self._fipe_client.years(brand.fipe_code, model['codigo'])
            details = await self._fetch_details(brand.fipe_code, model['codigo'], years)

            if details:
                year = self._format_year(details['AnoModelo'])
                text = '\n'.join(
                    [
                        f'{brand.emoji} *{details["Marca"]} {details["Modelo"]}*',
                        f'📅 {year}   ⛽ {details["Combustivel"]}',
                        f'💰 {details["Valor"]}',
                        f'📋 FIPE: {details["CodigoFipe"]}',
                        brand.origin,
                    ]
                )
            else:
                text = f'{brand.emoji} *{brand.name} {model["nome"]}*\n{brand.origin}'

            return [Reply.to(data).text(text)]
        except Exception as error:
            if is_transient(error):
                raise
            logger.exception('upstream_failed', upstream='parallelum')
            return [Reply.to(data).text('Ops, não consegui consultar a FIPE agora! 🚗')]

    async def _fetch_details(
        self, brand_code: str, model_code: int, years: list[dict]
    ) -> dict | None:
        shuffled = years.copy()
        random.shuffle(shuffled)
        for year in shuffled[: self.MAX_YEAR_RETRIES]:
            details = await self._fipe_client.details(brand_code, model_code, year['codigo'])
            if 'error' not in details:
                return details
        return None

    @classmethod
    def _format_year(cls, year: int) -> str:
        if year > cls.MAX_VALID_YEAR:
            return '0 km'
        return str(year)
