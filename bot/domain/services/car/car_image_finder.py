from typing import ClassVar

import httpx
import structlog

from bot.domain.services.car.car_model_name import CarModelName
from bot.domain.services.outside.wikimedia_client import WikimediaClient

logger = structlog.get_logger()


class CarImageFinder:
    _LOOKUP_ERRORS: ClassVar[tuple[type[Exception], ...]] = (httpx.HTTPError, KeyError, ValueError)

    def __init__(self, wikimedia_client: WikimediaClient) -> None:
        self._wikimedia_client = wikimedia_client

    async def find(self, brand_name: str, model_name: str, *, wiki_only: bool) -> str | None:
        try:
            thumb = await self._find_model_image(brand_name, model_name, wiki_only=wiki_only)
        except self._LOOKUP_ERRORS:
            logger.warning(
                'upstream_failed', upstream='wikipedia', brand=brand_name, model=model_name
            )
            thumb = None
        if thumb:
            return thumb
        try:
            return await self._find_brand_logo(brand_name)
        except self._LOOKUP_ERRORS:
            return None

    async def _find_model_image(
        self, brand_name: str, model_name: str, *, wiki_only: bool
    ) -> str | None:
        wiki_name = CarModelName.wiki(model_name)
        page = await self._wikimedia_client.search_wikipedia(f'{brand_name} {wiki_name} car')
        if page.thumbnail and not CarModelName.is_brand_only_page(page.title):
            return page.thumbnail
        if wiki_only:
            return None
        base_name = CarModelName.base(model_name)
        commons = await self._wikimedia_client.search_commons_files(f'{brand_name} {base_name}')
        return commons.thumbnail

    async def _find_brand_logo(self, brand_name: str) -> str | None:
        page = await self._wikimedia_client.search_wikipedia(
            f'{brand_name} automobile manufacturer'
        )
        return page.thumbnail
