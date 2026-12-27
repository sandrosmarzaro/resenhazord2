import random
import re
from http import HTTPStatus
from re import Pattern
from typing import ClassVar

import httpx
import structlog
lazy from bs4 import BeautifulSoup, Tag  # type: ignore[syntax]

from bot.data.media.browser_headers import BROWSER_HEADERS
from bot.domain.exceptions import ExternalServiceError
from bot.domain.services.adult.minors_filter import MinorsFilter
from bot.ports.outside.http_port import HttpPort

logger = structlog.get_logger()


class Rule34Images:
    """Finds one image: on rule34.xxx, which answers a CAPTCHA now and then, or on paheal.

    Both refuse tags that point to minors. That is a denylist over tags people write, so it
    reduces the risk and can't rule it out. Rule34.xxx sends what has no tags to check, and
    paheal doesn't."""

    RANDOM_PAGE_URL = 'https://rule34.xxx/index.php?page=post&s=random'
    POSTS_URL = 'https://rule34.paheal.net/api/danbooru/find_posts'
    REQUEST_TIMEOUT_SECONDS = 30.0
    PAGE_SIZE = 25
    # Inside the 260k pages of 2026, and the archive only grows.
    MAX_PAGE = 200_000
    IMAGE_EXTENSIONS: ClassVar[tuple[str, ...]] = ('.png', '.jpg', '.jpeg')
    # The gateway hands these URLs to Baileys, which would also read a local path.
    RULE34_CDN_URL: ClassVar[Pattern[str]] = re.compile(
        r'https://[a-z0-9-]+\.rule34\.xxx/[\w/.?=&-]+'
    )
    PAHEAL_CDN_URL: ClassVar[Pattern[str]] = re.compile(
        r'https://[a-z0-9-]+\.paheal-cdn\.net/[\w/.-]+'
    )
    # What uploaders leave on a post nobody has tagged yet.
    PLACEHOLDER_TAG = 'tagme'
    MIN_TAGS = 3

    def __init__(self, http: HttpPort) -> None:
        self._http = http

    async def fetch(self) -> str:
        return await self._from_rule34() or await self._from_paheal()

    async def _from_rule34(self) -> str | None:
        try:
            response = await self._http.get(
                self.RANDOM_PAGE_URL,
                timeout=self.REQUEST_TIMEOUT_SECONDS,
                headers=BROWSER_HEADERS,
            )
            if response.status_code == HTTPStatus.FORBIDDEN:
                logger.info('rule34_fallback', reason='captcha')
                return None
            response.raise_for_status()
        except httpx.HTTPError as error:
            logger.warning('upstream_failed', upstream='rule34', error=str(error))
            return None
        return self._image_of(BeautifulSoup(response.text, 'html.parser'))

    @classmethod
    def _image_of(cls, page: BeautifulSoup) -> str | None:
        # Skips the banner that shares the box, and a video post has no image at all.
        images = [
            image
            for image in page.select('div.flexi img')
            if cls.RULE34_CDN_URL.fullmatch(str(image.get('src')))
        ]
        if not images:
            logger.info('rule34_fallback', reason='no_image')
            return None
        sidebar = [link.text for link in page.select('#tag-sidebar li a[href*="tags="]')]
        tags = [*str(images[0].get('alt', '')).split(), *sidebar]
        if cls._mentions_minors(tags):
            logger.info('rule34_fallback', reason='minor_tags')
            return None
        if not tags:
            logger.info('rule34_sent_without_tags')
        return str(images[0]['src'])

    async def _from_paheal(self) -> str:
        response = await self._http.get(
            self.POSTS_URL,
            params={'limit': self.PAGE_SIZE, 'page': random.randint(1, self.MAX_PAGE)},
            timeout=self.REQUEST_TIMEOUT_SECONDS,
            headers=BROWSER_HEADERS,
        )
        response.raise_for_status()

        posts = BeautifulSoup(response.text, 'html.parser').select('post')
        images = [str(post['file_url']) for post in posts if self._is_sendable(post)]
        if not images:
            msg = 'Nenhuma imagem encontrada'
            raise ExternalServiceError(msg)
        return random.choice(images)

    @classmethod
    def _is_sendable(cls, post: Tag) -> bool:
        # Filtered here and not in the search: the API refuses a longer negative query,
        # and a shorter one takes seconds on deep pages.
        tags = str(post['tags']).lower().split()
        file_name = str(post['file_name']).lower()
        return (
            len(tags) >= cls.MIN_TAGS
            and cls.PLACEHOLDER_TAG not in tags
            and not cls._mentions_minors([*tags, file_name])
            and file_name.endswith(cls.IMAGE_EXTENSIONS)
            and cls.PAHEAL_CDN_URL.fullmatch(str(post['file_url'])) is not None
        )

    @staticmethod
    def _mentions_minors(texts: list[str]) -> bool:
        return MinorsFilter.flags('rule34', texts)
