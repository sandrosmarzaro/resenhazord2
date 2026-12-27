import random
import re

import structlog

from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import (
    Category,
    CommandConfig,
    Flag,
    OptionDef,
    ParsedCommand,
    Platform,
)
from bot.domain.models.contents.message import BotMessage
from bot.domain.shared.transient_errors import is_transient
from bot.ports.outside.http_port import HttpPort

logger = structlog.get_logger()


class PuppyCommand(Command):
    def __init__(self, http: HttpPort) -> None:
        super().__init__()
        self._http = http

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='puppy',
            flags=[Flag.SHOW, Flag.DM],
            options=[OptionDef(name='tipo', values=['dog', 'cat'])],
            category=Category.RANDOM,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Receba uma foto aleatória de cachorro ou gato.'

    @staticmethod
    def _extract_breed(image_url: str) -> str:
        match = re.search(r'breeds/([^/]+)/', image_url)
        if not match:
            return 'Cachorro'
        return ' '.join(word.capitalize() for word in match.group(1).split('-'))

    async def _fetch_dog(self, data: CommandData) -> list[BotMessage]:
        response = await self._http.get('https://dog.ceo/api/breeds/image/random')
        response.raise_for_status()
        image_url = response.json()['message']
        breed = self._extract_breed(image_url)
        buffer = await self._http.get_buffer(image_url)
        return [Reply.to(data).image_buffer(buffer, f'🐶 {breed}')]

    async def _fetch_cat(self, data: CommandData) -> list[BotMessage]:
        response = await self._http.get('https://cataas.com/cat?json=true')
        response.raise_for_status()
        image_url = response.json()['url']
        buffer = await self._http.get_buffer(image_url, headers={'Accept': '*/*'})
        return [Reply.to(data).image_buffer(buffer, '🐱 Gato')]

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        try:
            tipo = parsed.options.get('tipo') or random.choice(['dog', 'cat'])
            if tipo == 'dog':
                return await self._fetch_dog(data)
            return await self._fetch_cat(data)
        except Exception as error:
            if is_transient(error):
                raise
            logger.exception('upstream_failed', upstream='dog.ceo/cataas')
            return [Reply.to(data).text('Ops, não consegui pegar a imagem agora! 🐾')]
