import json
from typing import ClassVar

from bot.data.media.browser_headers import BROWSER_HEADERS
from bot.ports.outside.http_port import HttpPort


class InstagramReels:
    # A logged-out visit brings its first reels inside the HTML, with no account or token.
    FEED_URL: ClassVar[str] = 'https://www.instagram.com/reels/'
    # Without a navigation request the page comes with no reels.
    PAGE_HEADERS: ClassVar[dict[str, str]] = {**BROWSER_HEADERS, 'Sec-Fetch-Mode': 'navigate'}
    FEED_MARKER: ClassVar[str] = '"xig_logged_out_reels_feed":'
    REEL_URL: ClassVar[str] = 'https://www.instagram.com/reel/{code}/'

    def __init__(self, http: HttpPort) -> None:
        self._http = http

    async def feed(self) -> list[str]:
        page = await self._http.get(self.FEED_URL, headers=self.PAGE_HEADERS)
        page.raise_for_status()
        start = page.text.find(self.FEED_MARKER)
        if start < 0:
            msg = 'Instagram Reels page opened no feed'
            raise RuntimeError(msg)

        feed, _ = json.JSONDecoder().raw_decode(page.text, start + len(self.FEED_MARKER))
        if not feed['edges']:
            msg = 'Instagram Reels feed came back empty'
            raise RuntimeError(msg)
        return [self.REEL_URL.format(code=edge['node']['code']) for edge in feed['edges']]
