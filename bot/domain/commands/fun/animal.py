import random
import re
from http import HTTPStatus

import anyio
import httpx
import structlog

from bot.data.fun.animal import ANIMAL_EMOJIS, ANIMAL_NAMES, ANIMAL_WIKIPEDIA_TITLES
from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import Category, CommandConfig, Flag, ParsedCommand, Platform
from bot.domain.models.contents.message import BotMessage
from bot.domain.services.outside.translator import Translator
from bot.domain.shared.transient_errors import is_transient
from bot.ports.outside.http_port import HttpPort

logger = structlog.get_logger()


class AnimalCommand(Command):
    API_BASE = 'https://en.wikipedia.org/api/rest_v1/page/summary'
    USER_AGENT = (
        'ResenhazordBot/2.0 (https://github.com/smarzaro/resenhazord2; bot@resenhazord.com)'
    )
    MAX_RETRIES = 3
    TIMEOUT = 10.0
    MAX_FACT_LENGTH = 300
    RATE_LIMIT_DEFAULT_WAIT = 60

    def __init__(self, http: HttpPort, translator: Translator) -> None:
        super().__init__()
        self._http = http
        self._translator = translator

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='animal',
            flags=[Flag.SHOW, Flag.DM],
            category=Category.RANDOM,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Receba uma foto e curiosidade de um animal aleatório.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        animal_keys = list(ANIMAL_WIKIPEDIA_TITLES.keys())
        animal_type = random.choice(animal_keys)
        wiki_title = ANIMAL_WIKIPEDIA_TITLES[animal_type]

        try:
            animal_data = await self._fetch_with_rate_limit(wiki_title)
            fact = await self._translator.to_pt(self._extract_fact(animal_data['extract']))
            caption = f'*{ANIMAL_EMOJIS[animal_type]} {ANIMAL_NAMES[animal_type]}*\n\n> {fact}'

            thumbnail = animal_data.get('thumbnail')
            if not thumbnail:
                return [Reply.to(data).text(caption)]

            buffer = await self._http.get_buffer(
                thumbnail['source'],
                headers={'User-Agent': self.USER_AGENT},
            )
            return [Reply.to(data).image_buffer(buffer, caption)]
        except Exception as error:
            if is_transient(error):
                raise
            logger.exception('upstream_failed', upstream='wikipedia/github')
            return [Reply.to(data).text('Ops, não achei nenhum bichinho agora! 🐾')]

    async def _fetch_with_rate_limit(self, wiki_title: str) -> dict:
        response = await self._fetch_summary(wiki_title)
        for _ in range(self.MAX_RETRIES):
            if response.status_code != HTTPStatus.TOO_MANY_REQUESTS:
                break
            retry_after = response.headers.get('retry-after')
            await anyio.sleep(int(retry_after) if retry_after else self.RATE_LIMIT_DEFAULT_WAIT)
            response = await self._fetch_summary(wiki_title)
        response.raise_for_status()
        return response.json()

    async def _fetch_summary(self, wiki_title: str) -> httpx.Response:
        return await self._http.get(
            f'{self.API_BASE}/{wiki_title}',
            timeout=self.TIMEOUT,
            headers={'User-Agent': self.USER_AGENT},
        )

    @classmethod
    def _extract_fact(cls, extract: str) -> str:
        sentences = re.findall(r'[^.!?]*[.!?]+', extract)
        if not sentences:
            return extract.strip()
        fact = ''.join(sentences[:2]).strip()
        if len(fact) > cls.MAX_FACT_LENGTH:
            return sentences[0].strip()
        return fact
