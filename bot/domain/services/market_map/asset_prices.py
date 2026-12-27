import httpx
import structlog

from bot.data.info.currency import COINGECKO_IDS, ROBUX, ROBUX_STORE_PACK
from bot.ports.outside.http_port import HttpPort

logger = structlog.get_logger()


class AssetPrices:
    RATES_URL = 'https://cdn.moneyconvert.net/api/latest.json'
    COINGECKO_URL = 'https://api.coingecko.com/api/v3/simple/price'

    def __init__(self, http: HttpPort) -> None:
        self._http = http

    async def in_reais(self) -> dict[str, float]:
        # CoinGecko goes first so the ,moeda contract call still reaches it on the
        # GitHub runners that moneyconvert blocks.
        coingecko_prices = await self._coingecko_prices()
        response = await self._http.get(self.RATES_URL)
        response.raise_for_status()
        rates = response.json()['rates']
        reais_per_dollar = rates['BRL']
        prices = {code: reais_per_dollar / rate for code, rate in rates.items()}
        prices[ROBUX] = reais_per_dollar * ROBUX_STORE_PACK.dollars / ROBUX_STORE_PACK.robux
        return prices | coingecko_prices

    async def _coingecko_prices(self) -> dict[str, float]:
        params = {'ids': ','.join(COINGECKO_IDS.values()), 'vs_currencies': 'brl'}
        try:
            response = await self._http.get(self.COINGECKO_URL, params=params)
            response.raise_for_status()
            coins = response.json()
            return {code: coins[coin_id]['brl'] for code, coin_id in COINGECKO_IDS.items()}
        except (httpx.HTTPError, KeyError) as error:
            logger.warning('upstream_failed', upstream='coingecko', error=str(error))
            return {}
