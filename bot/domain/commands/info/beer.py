import random
import re
from http import HTTPStatus

import httpx
import structlog

from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.exceptions import ExternalServiceError
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import Category, CommandConfig, Flag, ParsedCommand, Platform
from bot.domain.models.contents.message import BotMessage
from bot.ports.outside.http_port import HttpPort

logger = structlog.get_logger()


class BeerCommand(Command):
    SEARCH_URL = 'https://world.openfoodfacts.org/cgi/search.pl'
    PAGE_SIZE = 20
    # Anonymous search answers 401 past page ~10; a logged-in session reaches the
    # whole catalogue (~12k beers, ~620 pages).
    ANONYMOUS_MAX_PAGE = 10
    SESSION_MAX_PAGE = 600

    def __init__(self, http: HttpPort, off_session: str = '') -> None:
        super().__init__()
        self._http = http
        self._off_session = off_session

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='cerveja',
            aliases=['beer'],
            flags=[Flag.SHOW, Flag.DM],
            category=Category.RANDOM,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Receba uma cerveja aleatória com imagem.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        try:
            beer = await self._get_random_beer()
            lines = [f'🍺 *{beer["name"]}*', f'🏭 _{beer["brand"]}_', '']

            drink_parts: list[str] = []
            if beer.get('alcohol') is not None:
                drink_parts.append(f'{beer["alcohol"]}%')
            if beer.get('quantity'):
                drink_parts.append(beer['quantity'])
            if drink_parts:
                lines.append(f'🍷 {" · ".join(drink_parts)}')

            location: list[str] = []
            if beer.get('origin'):
                location.append(f'📍 _{beer["origin"]}_')
            if beer.get('sold_in'):
                location.append(f'🌍 _{beer["sold_in"]}_')
            if location:
                lines.append('   '.join(location))
            if beer.get('ingredients'):
                lines.append(f'\n> {beer["ingredients"]}')

            return [Reply.to(data).image(beer['image_url'], '\n'.join(lines))]
        except Exception:
            logger.exception('upstream_failed', upstream='openfoodfacts')
            return [Reply.to(data).text('Ops, não achei uma cerveja agora! 🍺')]

    async def _get_random_beer(self) -> dict:
        max_page = self.SESSION_MAX_PAGE if self._off_session else self.ANONYMOUS_MAX_PAGE
        page = random.randint(1, max_page)
        try:
            return await self._fetch_beer_from_page(page)
        except ValueError, httpx.HTTPError:
            retry_page = random.randint(1, self.ANONYMOUS_MAX_PAGE)
            return await self._fetch_beer_from_page(retry_page)

    async def _fetch_beer_from_page(self, page: int) -> dict:
        response = await self._http.get(
            self.SEARCH_URL,
            params={
                'action': 'process',
                'tagtype_0': 'categories',
                'tag_contains_0': 'contains',
                'tag_0': 'beers',
                'page_size': self.PAGE_SIZE,
                'page': page,
                'json': 1,
            },
            headers={'Cookie': f'session={self._off_session}'} if self._off_session else None,
        )
        if response.status_code == HTTPStatus.UNAUTHORIZED:
            logger.warning('off_search_unauthorized', page=page)
        response.raise_for_status()
        all_products = response.json()['products']
        products = [p for p in all_products if p.get('product_name') and p.get('image_front_url')]

        if not products:
            msg = 'Nenhuma cerveja encontrada'
            raise ExternalServiceError(msg)

        product = random.choice(products)
        return {
            'name': product['product_name'],
            'brand': product.get('brands', 'Desconhecida'),
            'image_url': product['image_front_url'],
            'alcohol': (product.get('nutriments') or {}).get('alcohol_100g'),
            'quantity': product.get('quantity') or None,
            'origin': self._strip_lang_prefixes(product.get('origins')),
            'sold_in': self._strip_lang_prefixes(product.get('countries')),
            'ingredients': product.get('ingredients_text') or None,
        }

    @staticmethod
    def _strip_lang_prefixes(value: str | None) -> str | None:
        if not value:
            return None
        return re.sub(r'\b[a-z]{2}:', '', value, flags=re.IGNORECASE).strip() or None
