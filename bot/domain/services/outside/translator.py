from typing import ClassVar

import httpx
import structlog

from bot.ports.outside.http_port import HttpPort

logger = structlog.get_logger()


class Translator:
    # Google blocks each client id per IP on its own. The gtx client gets the "unusual
    # traffic" 429 for hours on datacenter IPs, while the Chrome dictionary extension's
    # client still answers from the same IP, so it goes first.
    DICTIONARY_URL = 'https://translate.googleapis.com/translate_a/t'
    TRANSLATE_URL = 'https://translate.googleapis.com/translate_a/single'
    _ERRORS: ClassVar[tuple[type[Exception], ...]] = (
        httpx.HTTPError,
        KeyError,
        IndexError,
        TypeError,
        ValueError,
    )

    def __init__(self, http: HttpPort) -> None:
        self._http = http

    async def to_pt(self, text: str) -> str:
        return await self.translate(text, source='en', target='pt')

    async def translate(self, text: str, *, source: str = 'en', target: str = 'pt') -> str:
        params = {'sl': source, 'tl': target, 'q': text}
        try:
            return await self._translate_dictionary(params)
        except self._ERRORS:
            logger.warning(
                'upstream_failed', upstream='google-dictionary', source=source, target=target
            )
        try:
            return await self._translate_web(params)
        except self._ERRORS:
            logger.warning(
                'upstream_failed', upstream='google-translate', source=source, target=target
            )
            return text

    async def _translate_web(self, params: dict[str, str]) -> str:
        response = await self._http.get(
            self.TRANSLATE_URL, params={'client': 'gtx', 'dt': 't', **params}
        )
        response.raise_for_status()
        segments = response.json()[0]
        return ''.join(seg[0] for seg in segments if seg[0])

    async def _translate_dictionary(self, params: dict[str, str]) -> str:
        response = await self._http.get(
            self.DICTIONARY_URL, params={'client': 'dict-chrome-ex', **params}
        )
        response.raise_for_status()
        return response.json()[0]
