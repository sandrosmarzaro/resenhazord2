from collections.abc import Awaitable, Callable

import httpx
import structlog

from bot.data.adult.hentai_gallery import HentaiGallery
from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.exceptions import BotError, ExternalServiceError
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import (
    Category,
    CommandConfig,
    CommandScope,
    Flag,
    ParsedCommand,
    Platform,
)
from bot.domain.models.contents.message import BotMessage
from bot.domain.services.hentai.ehentai_scraper import EHentaiScraper
from bot.domain.services.hentai.hitomi_scraper import HitomiScraper
from bot.domain.services.hentai.nhentai_scraper import NhentaiScraper
from bot.ports.outside.http_port import HttpPort

logger = structlog.get_logger()


class HentaiCommand(Command):
    MAX_TAGS_SHOWN = 10
    COVER_RETRIES = 3

    def __init__(
        self,
        http: HttpPort,
        ehentai: EHentaiScraper,
        hitomi: HitomiScraper,
        nhentai: NhentaiScraper,
    ) -> None:
        super().__init__()
        self._http = http
        # In the order the default tries them.
        self._sources = {'ehentai': ehentai, 'hitomi': hitomi, 'nhentai': nhentai}

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='hentai',
            flags=[Flag.DM, Flag.SHOW, *self._sources],
            category=Category.RANDOM,
            scope=CommandScope.NSFW,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Recebe um hentai aleatório com infos do E-Hentai (18+).'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        fetch_fn = self._select_source(parsed)

        last_error: Exception | None = None
        for _ in range(self.COVER_RETRIES):
            try:
                gallery = await fetch_fn()
                if gallery.may_depict_minors:
                    continue
                cover = await self._http.get_buffer(
                    gallery.cover_url,
                    headers=gallery.cover_headers,
                )
                caption = self._build_caption(gallery)
                return [Reply.to(data).image_buffer(cover, caption)]
            except BotError:
                raise
            except Exception as exc:
                last_error = exc
                logger.exception('upstream_failed', upstream='hentai')

        if last_error:
            raise last_error
        msg = 'All hentai fetch attempts failed'
        raise ExternalServiceError(msg)

    def _select_source(self, parsed: ParsedCommand) -> Callable[[], Awaitable[HentaiGallery]]:
        chosen = (source.fetch for flag, source in self._sources.items() if flag in parsed.flags)
        return next(chosen, self._fetch_default)

    async def _fetch_default(self) -> HentaiGallery:
        *fallbacks, (_, last) = self._sources.items()
        for name, source in fallbacks:
            try:
                return await source.fetch()
            except httpx.HTTPError, ValueError, KeyError, IndexError, ExternalServiceError:
                logger.warning('upstream_failed', upstream=name)
        return await last.fetch()

    @classmethod
    def _build_caption(cls, g: HentaiGallery) -> str:
        has_jap = g.japanese_title and g.japanese_title != g.title
        jap_title = f'\n🗾 _{g.japanese_title}_' if has_jap else ''
        artists = ', '.join(g.artists) if g.artists else '—'
        groups = ', '.join(g.groups) if g.groups else '—'

        shown_tags = g.tags[: cls.MAX_TAGS_SHOWN]
        extra = len(g.tags) - cls.MAX_TAGS_SHOWN
        extra_suffix = f' e mais {extra}' if extra > 0 else ''
        tags_str = ', '.join(shown_tags) + extra_suffix if shown_tags else '—'

        return '\n'.join(
            [
                f'📖 *{g.title}*{jap_title}',
                '',
                f'✍️ {artists}',
                f'👥 {groups}',
                f'📚 {g.gallery_type}',
                f'🌐 {g.language}',
                '',
                f'🏷️ {tags_str}',
                f'📄 {g.pages}',
                f'📅 {g.date}',
                '',
                f'🔗 {g.url}',
            ]
        )
