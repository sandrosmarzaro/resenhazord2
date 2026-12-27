import random

import structlog

from bot.data.car_brands import FIPE_BRANDS
from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.config import Category, CommandConfig, ParsedCommand, Platform
from bot.domain.models.command_data import CommandData
from bot.domain.models.message import BotMessage
from bot.domain.transient_errors import is_transient
from bot.infrastructure.fipe_client import FipeClient

logger = structlog.get_logger()


class FipeCommand(Command):
    MAX_YEAR_RETRIES = 3
    MAX_VALID_YEAR = 2030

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
            model = random.choice(await FipeClient.models(brand.fipe_code))
            years = await FipeClient.years(brand.fipe_code, model['codigo'])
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
            details = await FipeClient.details(brand_code, model_code, year['codigo'])
            if 'error' not in details:
                return details
        return None

    @classmethod
    def _format_year(cls, year: int) -> str:
        if year > cls.MAX_VALID_YEAR:
            return '0 km'
        return str(year)
