import html
import random
import re
import unicodedata
from pathlib import Path
from typing import ClassVar

import structlog
lazy from bs4 import BeautifulSoup  # type: ignore[syntax]

from bot.data.adult.porn_categories import PORN_CATEGORIES
from bot.data.media.browser_headers import BROWSER_HEADERS
from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.exceptions import ExternalServiceError
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import (
    ArgType,
    Category,
    CommandConfig,
    CommandScope,
    Flag,
    ParsedCommand,
    Platform,
)
from bot.domain.models.contents.media_source import MediaUrl, held
from bot.domain.models.contents.message import BotMessage
from bot.domain.models.contents.video_content import VideoContent
from bot.domain.models.media.download_target import DownloadTarget
from bot.domain.services.adult.minors_filter import MinorsFilter
from bot.domain.services.adult.redgifs import RedGifs
from bot.domain.shared.text import strip_accents
from bot.ports.outside.http_port import HttpPort

logger = structlog.get_logger()


class PornoCommand(Command):
    MAX_PAGE = 50
    # Where a law requires age verification, xvideos keeps the mp4 only in the JSON-LD.
    VIDEO_URL_PATTERNS: ClassVar[tuple[str, ...]] = (
        r"setVideoUrlLow\('([^']+)'\)",
        r"setVideoUrlHigh\('([^']+)'\)",
        r'"contentUrl"\s*:\s*"([^"]+)"',
    )
    # WhatsApp's thumbnail is drawn from the page's preview image, not the whole video.
    THUMBNAIL_URL_PATTERNS: ClassVar[tuple[str, ...]] = (
        r'<meta property="og:image" content="([^"]+)"',
        r'"thumbnailUrl"\s*:\s*\[?\s*"([^"]+)"',
    )

    # The minors check and the search must see the same plain string.
    NOT_SEARCHABLE: ClassVar[re.Pattern[str]] = re.compile(r'[^a-z0-9]+')
    INVISIBLE_CATEGORY = 'Cf'

    def __init__(self, http: HttpPort, redgifs: RedGifs, *, spool: Path | None = None) -> None:
        super().__init__()
        self._http = http
        self._redgifs = redgifs
        # Where downloads land when the platform takes reply media from disk (#437, #462).
        self._spool = spool

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='porno',
            aliases=['porn'],
            args=ArgType.OPTIONAL,
            args_label='busca',
            flags=[Flag.SHOW, Flag.DM],
            category=Category.RANDOM,
            scope=CommandScope.NSFW,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Recebe um vídeo adulto aleatório, ou um da sua busca (18+).'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        if term := self._search_term(parsed.rest):
            return await self._searched_porn(data, term)
        return await self._real_porn(data)

    @classmethod
    def _search_term(cls, text: str) -> str:
        visible = ''.join(
            char
            for char in unicodedata.normalize('NFKC', text)
            if unicodedata.category(char) != cls.INVISIBLE_CATEGORY
        )
        return cls.NOT_SEARCHABLE.sub(' ', strip_accents(visible.casefold())).strip()

    async def _searched_porn(self, data: CommandData, term: str) -> list[BotMessage]:
        if MinorsFilter.flags('redgifs', [term]):
            return [Reply.to(data).text('Essa busca não rola 🚫')]
        media = await self._redgifs.random_media(self._tag_of(term))
        if media.is_video:
            target = DownloadTarget.for_reply(self._spool, data.reply_media_max_bytes)
            video = await self._redgifs.download(media.url, target)
            return [Reply.to(data).send(VideoContent(held(video), 'Aqui está seu vídeo 🤤'))]
        return [Reply.to(data).image(media.url, 'Aqui está sua imagem 🤤')]

    @staticmethod
    def _tag_of(term: str) -> str:
        spellings = (term, f'{term}s', term.removesuffix('s'))
        return next((PORN_CATEGORIES[one] for one in spellings if one in PORN_CATEGORIES), term)

    async def _real_porn(self, data: CommandData) -> list[BotMessage]:
        try:
            result = await self._scrape_random_video()
            thumbnail_url = result.get('thumbnail_url')
            return [
                Reply.to(data).send(
                    VideoContent(
                        MediaUrl(result['url']), result['title'], thumbnail_url=thumbnail_url
                    )
                )
            ]
        except Exception:
            logger.exception('upstream_failed', upstream='xvideos')
            return [
                Reply.to(data).text(
                    'Não consegui baixar seu vídeo, vai ter que ficar molhadinho 🥶'
                )
            ]

    async def _scrape_random_video(self) -> dict[str, str]:
        page = random.randint(1, self.MAX_PAGE)
        listing_url = f'https://www.xvideos.com/new/{page}'

        listing_resp = await self._http.get(listing_url, timeout=30.0, headers=BROWSER_HEADERS)
        listing_resp.raise_for_status()

        soup = BeautifulSoup(listing_resp.text, 'html.parser')
        links: list[str] = []
        for a in soup.select('div.thumb-block a[href^="/video"]'):
            href = a.get('href')
            if isinstance(href, str) and href not in links:
                links.append(href)

        if not links:
            msg = 'Nenhum vídeo encontrado na listagem'
            raise ExternalServiceError(msg)

        random_link = random.choice(links)
        video_page_url = f'https://www.xvideos.com{random_link}'

        video_resp = await self._http.get(video_page_url, timeout=30.0, headers=BROWSER_HEADERS)
        video_resp.raise_for_status()
        page_html = video_resp.text

        title_match = re.search(r'<title>([^<]+)</title>', page_html)
        if title_match:
            title = html.unescape(title_match.group(1).replace(' - XVIDEOS.COM', '').strip())
        else:
            title = 'Vídeo'

        video_url = self._first_match(self.VIDEO_URL_PATTERNS, page_html)
        if not video_url:
            msg = 'Não foi possível extrair URL do vídeo'
            raise ExternalServiceError(msg)

        video = {'url': video_url, 'title': title}
        thumbnail_url = self._first_match(self.THUMBNAIL_URL_PATTERNS, page_html)
        if thumbnail_url:
            video['thumbnail_url'] = thumbnail_url
        return video

    @staticmethod
    def _first_match(patterns: tuple[str, ...], page_html: str) -> str | None:
        return next(
            (match.group(1) for pattern in patterns if (match := re.search(pattern, page_html))),
            None,
        )
