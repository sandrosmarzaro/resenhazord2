"""Markets, periods and colours behind ,screener, the market heatmap.

Quotes come from TradingView's undocumented scanner, the Ibovespa weights and
sectors from the B3 index portfolio. Both answer without a key (probed 2026-12-03).
"""

from dataclasses import dataclass
from datetime import timedelta

TRADINGVIEW_SCAN_URL = 'https://scanner.tradingview.com/{screener}/scan'
TRADINGVIEW_SCAN_LIMIT = 1000
# The period's change column goes after these.
TRADINGVIEW_COLUMNS: tuple[str, ...] = (
    'name',
    'sector',
    'market_cap_basic',
    'Value.Traded',
    'current_session',
    'time',
    'description',
)
# current_session of the index row while the exchange trades.
TRADINGVIEW_LIVE_SESSION = 'market'
# update_mode says delayed_streaming_900 for every paper of both markets.
QUOTE_DELAY_MINUTES = 15

B3_PORTFOLIO_URL = (
    'https://sistemaswebb3-listados.b3.com.br/indexProxy/indexCall/GetPortfolioDay/{query}'
)
# segment 2 lists the papers with their sector; pageSize covers the whole index.
B3_PORTFOLIO_QUERY: frozendict[str, str | int] = frozendict(
    {'language': 'pt-br', 'pageNumber': 1, 'pageSize': 120, 'segment': '2'}
)

MARKET_MAP_TTL = timedelta(minutes=5)
MARKET_MAP_UNAVAILABLE = 'As cotações não responderam agora. Tenta de novo daqui a pouco! 📉'


@dataclass(frozen=True)
class Market:
    name: str
    screener: str
    index_ticker: str
    constituents: str
    # B3 index whose portfolio gives the tile weight and sector; None sizes by market cap.
    b3_index: str | None = None


@dataclass(frozen=True)
class Period:
    label: str
    column: str
    # Change, in percent, drawn fully red or green.
    saturation: float


IBOVESPA = Market(
    name='Ibovespa',
    screener='brazil',
    index_ticker='BMFBOVESPA:IBOV',
    constituents='SYML:BMFBOVESPA;IBOV',
    b3_index='IBOV',
)
SP500 = Market(
    name='S&P 500',
    screener='america',
    index_ticker='SP:SPX',
    constituents='SYML:SP;SPX',
)

DAY = Period(label='Dia', column='change', saturation=3)
WEEK = Period(label='Semana', column='Perf.W', saturation=6)
MONTH = Period(label='Mês', column='Perf.1M', saturation=10)
YEAR = Period(label='Ano', column='Perf.YTD', saturation=30)

# Lowercase and accentless, matched against each casefolded, accentless word.
MARKET_NAMES: frozendict[str, Market] = frozendict(
    {
        'b3': IBOVESPA,
        'br': IBOVESPA,
        'brasil': IBOVESPA,
        'ibov': IBOVESPA,
        'ibovespa': IBOVESPA,
        'eua': SP500,
        'usa': SP500,
        'sp': SP500,
        's&p': SP500,
        'sp500': SP500,
        's&p500': SP500,
    }
)

PERIOD_NAMES: frozendict[str, Period] = frozendict(
    {
        'dia': DAY,
        'hoje': DAY,
        'semana': WEEK,
        'mes': MONTH,
        'ano': YEAR,
    }
)

# The B3 segment before its slash, spaces collapsed. 27 segments fold into these.
B3_SECTORS: frozendict[str, str] = frozendict(
    {
        'Bens Indls': 'Bens Industriais',
        'Cons N Básico': 'Consumo Não Cíclico',
        'Cons N Cíclico': 'Consumo Não Cíclico',
        'Consumo Cíclico': 'Consumo Cíclico',
        'Diversos': 'Diversos',
        'Financ e Outros': 'Financeiro',
        'Financeiro e Outros': 'Financeiro',
        'Mats Básicos': 'Materiais Básicos',
        'Petróleo, Gás e Biocombustíveis': 'Petróleo e Gás',
        'Saúde': 'Saúde',
        'Tec.Informação': 'Tecnologia',
        'Telecomunicação': 'Telecomunicações',
        'Utilidade Públ': 'Utilidade Pública',
    }
)

TRADINGVIEW_SECTORS: frozendict[str, str] = frozendict(
    {
        'Commercial Services': 'Serviços Comerciais',
        'Communications': 'Comunicações',
        'Consumer Durables': 'Bens Duráveis',
        'Consumer Non-Durables': 'Bens Não Duráveis',
        'Consumer Services': 'Serviços ao Consumidor',
        'Distribution Services': 'Distribuição',
        'Electronic Technology': 'Tecnologia Eletrônica',
        'Energy Minerals': 'Energia',
        'Finance': 'Finanças',
        'Health Services': 'Serviços de Saúde',
        'Health Technology': 'Tecnologia em Saúde',
        'Industrial Services': 'Serviços Industriais',
        'Miscellaneous': 'Diversos',
        'Non-Energy Minerals': 'Mineração',
        'Process Industries': 'Indústria de Processos',
        'Producer Manufacturing': 'Bens de Capital',
        'Retail Trade': 'Varejo',
        'Technology Services': 'Serviços de Tecnologia',
        'Transportation': 'Transporte',
        'Utilities': 'Utilidade Pública',
    }
)

type Rgb = tuple[int, int, int]

# Finviz's scale: the stops sit at -1, -2/3, -1/3, 0, 1/3, 2/3 and 1 of the saturation.
CHANGE_COLORS: tuple[Rgb, ...] = (
    (246, 53, 56),
    (191, 64, 69),
    (139, 68, 78),
    (65, 69, 84),
    (53, 118, 78),
    (47, 158, 79),
    (48, 204, 90),
)
