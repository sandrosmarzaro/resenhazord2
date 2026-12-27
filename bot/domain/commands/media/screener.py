from typing import ClassVar

from bot.data.info.market_map import (
    DAY,
    IBOVESPA,
    MARKET_NAMES,
    PERIOD_NAMES,
    QUOTE_DELAY_MINUTES,
    Market,
    Period,
)
from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import (
    ArgType,
    Category,
    CommandConfig,
    Flag,
    ParsedCommand,
    Platform,
)
from bot.domain.models.contents.message import BotMessage
from bot.domain.models.market_map import MarketSnapshot
from bot.domain.services.market_map.market_heatmap import MarketHeatmap
from bot.domain.shared.text import signed_percent, strip_accents


class ScreenerCommand(Command):
    _OPTIONS: ClassVar[str] = (
        'Não conheço essa opção! 🤷‍♂️\n\n'
        'Uso: ,screener [mercado] [período]\n\n'
        '🇧🇷 b3: Ibovespa (padrão)\n'
        '🇺🇸 eua: S&P 500\n'
        '📅 dia (padrão), semana, mês ou ano'
    )

    def __init__(self, market_heatmap: MarketHeatmap) -> None:
        super().__init__()
        self._market_heatmap = market_heatmap

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='screener',
            aliases=['heatmap', 'mapa'],
            flags=[Flag.SHOW, Flag.DM],
            args=ArgType.OPTIONAL,
            args_label='mercado período',
            category=Category.INFORMATION,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Mapa de calor da bolsa, do Ibovespa ou do S&P 500, no dia, semana, mês ou ano.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        choice = self._choice(parsed.rest)
        if choice is None:
            return [Reply.to(data).text(self._OPTIONS)]
        snapshot, image = await self._market_heatmap.draw(*choice)
        return [Reply.to(data).image_buffer(image, self._caption(snapshot))]

    @staticmethod
    def _choice(text: str) -> tuple[Market, Period] | None:
        market, period = IBOVESPA, DAY
        for word in strip_accents(text.casefold()).split():
            if word in MARKET_NAMES:
                market = MARKET_NAMES[word]
                continue
            if word not in PERIOD_NAMES:
                return None
            period = PERIOD_NAMES[word]
        return market, period

    @staticmethod
    def _caption(snapshot: MarketSnapshot) -> str:
        rise, fall = snapshot.extremes()
        lines = [
            f'*{snapshot.market.name}* — {snapshot.period.label}',
            '   '.join(
                (
                    f'📊 {signed_percent(snapshot.index_change)}',
                    f'🔼 {rise.ticker} {signed_percent(rise.change)}',
                    f'🔽 {fall.ticker} {signed_percent(fall.change)}',
                )
            ),
            '',
            f'⏱️ Cotações com {QUOTE_DELAY_MINUTES} min de atraso.',
        ]
        if not snapshot.live:
            lines.append(f'🌙 Fora do pregão: dados do último pregão ({snapshot.session:%d/%m}).')
        if snapshot.missing:
            lines.append(f'⚠️ Fora do mapa: {", ".join(snapshot.missing)}.')
        return '\n'.join(lines)
