import random
import re
from http import HTTPStatus
from time import monotonic

import anyio
import structlog

from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.commands.games.card_booster import BoosterConfig, CardItem, booster_reply
from bot.domain.exceptions import ExternalServiceError
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import Category, CommandConfig, Flag, ParsedCommand, Platform
from bot.domain.models.contents.message import BotMessage
from bot.ports.outside.http_port import HttpPort

logger = structlog.get_logger()


class HearthstoneCommand(Command):
    BOOSTER_CONFIG = BoosterConfig()
    API_URL = 'https://us.api.blizzard.com/hearthstone/cards?locale=pt_BR'
    TOKEN_URL = 'https://oauth.battle.net/token'
    BOLD_RE = re.compile(r'</?b>')
    ITALIC_RE = re.compile(r'</?i>')
    # Renew a little early so a card request never carries a token about to expire.
    TOKEN_EXPIRY_MARGIN_SECONDS = 60

    def __init__(self, http: HttpPort, *, bnet_id: str = '', bnet_secret: str = '') -> None:
        super().__init__()
        self._http = http
        self._bnet_id = bnet_id
        self._bnet_secret = bnet_secret
        self._token: str | None = None
        self._token_expires_at = 0.0

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='hs',
            aliases=['hearthstone'],
            flags=['booster', Flag.SHOW, Flag.DM],
            category=Category.RANDOM,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Receba uma carta aleatória de Hearthstone.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        if 'booster' in parsed.flags:
            return await booster_reply(
                data,
                self._http,
                self._fetch_booster_items,
                config=self.BOOSTER_CONFIG,
                upstream=self.config.name,
            )

        token = await self._get_access_token()
        if not token:
            return [
                Reply.to(data).text(
                    'Não consegui entrar na Battle.net, manda a Blizzard tomar no cu! 🤷‍♂️'
                )
            ]

        headers = {'Authorization': f'Bearer {token}'}

        page_count = (await self._get_cards(headers, {'pageSize': 1}))['pageCount']

        page = random.randint(1, page_count)
        card = (await self._get_cards(headers, {'page': page, 'pageSize': 1}))['cards'][0]

        caption = self._build_caption(card)

        image_url = self._safe_text(card.get('image', ''))
        if not image_url:
            return [Reply.to(data).text('Essa carta não tem imagem 😅 Tenta outra!')]

        return [Reply.to(data).image(image_url, caption)]

    async def _fetch_booster_items(self) -> list[CardItem]:
        token = await self._get_access_token()
        if not token:
            msg = 'Hearthstone: OAuth token unavailable'
            raise ExternalServiceError(msg)

        headers = {'Authorization': f'Bearer {token}'}
        page_count = (await self._get_cards(headers, {'pageSize': 1}))['pageCount']

        pages = [random.randint(1, page_count) for _ in range(self.BOOSTER_CONFIG.count)]
        results: list[CardItem | None] = [None] * len(pages)

        async def _fetch(index: int, page: int) -> None:
            card = (await self._get_cards(headers, {'page': page, 'pageSize': 1}))['cards'][0]
            image_url = self._safe_text(card.get('image', ''))
            label = self._build_booster_label(card)
            results[index] = CardItem(image_url=image_url, label=label)

        async with anyio.create_task_group() as tg:
            for i, page in enumerate(pages):
                tg.start_soon(_fetch, i, page)

        items: list[CardItem] = [r for r in results if r is not None]

        return items

    def _build_booster_label(self, card: dict) -> str:
        name = self._safe_text(card.get('name', ''))
        stats: list[str] = []
        if card.get('manaCost') is not None:
            stats.append(f'💎{card["manaCost"]}')
        if card.get('attack') is not None:
            stats.append(f'⚔️{card["attack"]}')
        if card.get('health') is not None:
            stats.append(f'❤️{card["health"]}')
        return f'*{name}*' + ('\n' + '  '.join(stats) if stats else '')

    @staticmethod
    def _safe_text(value: object) -> str:
        if isinstance(value, str):
            return value
        if isinstance(value, dict):
            return str(value.get('pt_BR', value.get('en_US', next(iter(value.values()), ''))))
        return ''

    def _build_caption(self, card: dict) -> str:
        name = self._safe_text(card.get('name', ''))
        lines: list[str] = [f'*{name}*']

        stats: list[str] = []
        if card.get('manaCost') is not None:
            stats.append(f'💎 {card["manaCost"]}')
        if card.get('attack') is not None:
            stats.append(f'⚔️ {card["attack"]}')
        if card.get('health') is not None:
            stats.append(f'❤️ {card["health"]}')
        if stats:
            lines.append('   '.join(stats))

        raw_text = self._safe_text(card.get('text', ''))
        description = self.BOLD_RE.sub('*', raw_text)
        description = self.ITALIC_RE.sub('_', description)
        if description:
            lines.append(f'\n> {description}')

        flavor = self._safe_text(card.get('flavorText', ''))
        if flavor:
            lines.append(f'\n_{flavor}_')

        return '\n'.join(lines)

    async def _get_cards(self, headers: dict[str, str], params: dict[str, int]) -> dict:
        response = await self._http.get(self.API_URL, headers=headers, params=params)
        if response.status_code == HTTPStatus.UNAUTHORIZED:
            self._token = None
        response.raise_for_status()
        return response.json()

    async def _get_access_token(self) -> str | None:
        if self._token and monotonic() < self._token_expires_at:
            return self._token

        if not self._bnet_id or not self._bnet_secret:
            return None

        requested_at = monotonic()
        try:
            response = await self._http.post(
                self.TOKEN_URL,
                content=b'grant_type=client_credentials',
                headers={'Content-Type': 'application/x-www-form-urlencoded'},
                auth=(self._bnet_id, self._bnet_secret),
            )
            response.raise_for_status()
            body = response.json()
            token, lifetime = body['access_token'], body['expires_in']
        except Exception:
            logger.exception('upstream_failed', upstream='battle.net')
            return None
        self._token = token
        self._token_expires_at = requested_at + lifetime - self.TOKEN_EXPIRY_MARGIN_SECONDS
        return self._token
