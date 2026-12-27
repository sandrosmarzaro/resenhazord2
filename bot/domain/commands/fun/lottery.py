from datetime import UTC, datetime, timedelta

import httpx
import structlog

from bot.data.fun.bicho import ARG_TO_DRAW_ID, PRIZE_EMOJIS, REGION_PAGES
from bot.data.media.browser_headers import BROWSER_HEADERS
from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import (
    ArgType,
    Category,
    CommandConfig,
    OptionDef,
    ParsedCommand,
    Platform,
)
from bot.domain.models.contents.message import BotMessage
from bot.domain.parsers.bicho_page import parse_draws, parse_latest
from bot.domain.shared.transient_errors import is_transient
from bot.ports.outside.http_port import HttpPort

logger = structlog.get_logger()


class LotteryCommand(Command):
    BICHO_URL = 'https://www.eojogodobicho.com/deu-no-poste.html'
    YESTERDAY_URL = (
        'https://www.eojogodobicho.com/resultados/{region}/resultados-do-bicho-{date}.html'
    )
    REGION_URL = 'https://www.eojogodobicho.com/resultado-jogo-bicho-{page}.html'
    DEFAULT_REGION = 'rio'
    NO_DRAW_TODAY = 'Nenhum sorteio publicado ainda hoje. 🎲'

    def __init__(self, http: HttpPort) -> None:
        super().__init__()
        self._http = http

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='bicho',
            args=ArgType.OPTIONAL,
            args_pattern=r'^(?:ppt|ptm|pt|ptv|ptn|cor)?$',
            args_label='sorteio',
            options=[OptionDef(name='regiao', values=['rio', 'sp', 'mg', 'ba', 'go', 'ce'])],
            category=Category.INFORMATION,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Exibe os resultados do Jogo do Bicho do dia.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        region = parsed.options.get('regiao', self.DEFAULT_REGION)
        arg = parsed.rest.lower().strip()
        try:
            if region != self.DEFAULT_REGION:
                return [await self._region_draw(data, region, arg)]
            return await self._rio_draw(data, arg)
        except Exception as error:
            if is_transient(error):
                raise
            logger.exception('upstream_failed', upstream='eojogodobicho')
            return [
                Reply.to(data).text(
                    'Erro ao buscar resultados do Jogo do Bicho. Tente novamente! 🎲'
                )
            ]

    async def _rio_draw(self, data: CommandData, arg: str) -> list[BotMessage]:
        draws = parse_draws(await self._page(self.BICHO_URL))
        if arg:
            # The registry still runs ,bicho for an argument its pattern rejects.
            draw = next((d for d in draws if d['id'] == ARG_TO_DRAW_ID.get(arg)), None)
            if not draw:
                return [Reply.to(data).text(self.NO_DRAW_TODAY)]
            if not draw['published']:
                return [Reply.to(data).text(f'Sorteio {draw["label"]} ainda não foi publicado. ⏳')]
            return [self._format_draw(data, draw)]
        published = [d for d in draws if d['published']]
        if published:
            return [self._format_draw(data, published[-1])]
        return await self._fallback_yesterday(data)

    async def _region_draw(self, data: CommandData, region: str, arg: str) -> BotMessage:
        if arg:
            return Reply.to(data).text('Esses horários são só do Rio. Manda sem o horário! 🎲')
        url = self.REGION_URL.format(page=REGION_PAGES[region])
        draw = parse_latest(await self._page(url))
        if not draw:
            return Reply.to(data).text(self.NO_DRAW_TODAY)
        return self._format_draw(data, draw, yesterday=draw['yesterday'])

    async def _fallback_yesterday(self, data: CommandData) -> list[BotMessage]:
        yesterday = datetime.now(tz=UTC) - timedelta(days=1)
        date_str = yesterday.strftime('%d-%m-%Y')
        url = self.YESTERDAY_URL.format(region=self.DEFAULT_REGION, date=date_str)
        try:
            draws = parse_draws(await self._page(url))
            published = [d for d in draws if d['published']]
            if published:
                return [self._format_draw(data, published[-1], yesterday=True)]
        except httpx.HTTPError, ValueError, KeyError:
            logger.warning('upstream_failed', upstream='eojogodobicho', date=date_str)
        return [Reply.to(data).text(self.NO_DRAW_TODAY)]

    @staticmethod
    def _format_draw(data: CommandData, draw: dict, *, yesterday: bool = False) -> BotMessage:
        now = datetime.now(tz=UTC)
        if yesterday:
            display_date = now - timedelta(days=1)
            suffix = ' (ontem)'
        else:
            display_date = now
            suffix = ''
        date_str = display_date.strftime('%d/%m/%Y')
        lines = [
            f'🎲 *Jogo do Bicho — {draw["label"]}*{suffix}',
            f'📅 {date_str}',
            '',
        ]
        for i, prize in enumerate(draw['prizes']):
            emoji = PRIZE_EMOJIS[i] if i < len(PRIZE_EMOJIS) else f'{i + 1}:'
            lines.append(
                f'{emoji}  {prize["milhar"]} · {prize["emoji"]} *{prize["animal"]}* '
                f'(grupo {prize["group"]})'
            )
        return Reply.to(data).text('\n'.join(lines))

    async def _page(self, url: str) -> str:
        response = await self._http.get(url, headers=BROWSER_HEADERS)
        response.raise_for_status()
        return response.text
