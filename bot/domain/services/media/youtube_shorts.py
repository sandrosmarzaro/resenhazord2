import json
import re
from typing import Any, ClassVar

from bot.ports.outside.http_port import HttpPort
from bot.ports.outside.process_port import ProcessPort


class YouTubeShorts:
    SEARCH_SIZE: ClassVar[int] = 50
    MAX_DURATION_SECONDS: ClassVar[int] = 60
    SEARCH_TIMEOUT_SECONDS: ClassVar[float] = 60
    # A flat search result carries no width or height, so the tag is what steers it
    # toward Shorts and the duration is the only thing checked.
    SHORTS_TAG: ClassVar[str] = '#shorts'
    # A logged-out visit to the Shorts page opens the feed, and the web client asks the
    # sequence endpoint for the shorts that follow. Neither needs an account.
    FEED_URL: ClassVar[str] = 'https://www.youtube.com/shorts/'
    SEQUENCE_URL: ClassVar[str] = 'https://www.youtube.com/youtubei/v1/reel/reel_watch_sequence'
    SEQUENCE_PATTERN: ClassVar[re.Pattern[str]] = re.compile(r'"sequenceContinuation":"([^"]+)"')
    WEB_CLIENT: ClassVar[dict[str, str]] = {
        'clientName': 'WEB',
        'clientVersion': '2.20261119.01.00',
    }
    SHORT_URL: ClassVar[str] = 'https://www.youtube.com/shorts/{video_id}'

    def __init__(self, http: HttpPort, run_process: ProcessPort) -> None:
        self._http = http
        self._run_process = run_process

    async def search(self, term: str) -> list[str]:
        stdout, _ = await self._run_process(
            'yt-dlp',
            '--flat-playlist',
            '--dump-json',
            f'ytsearch{self.SEARCH_SIZE}:{term} {self.SHORTS_TAG}',
            timeout_seconds=self.SEARCH_TIMEOUT_SECONDS,
            error=RuntimeError,
        )
        entries = [json.loads(line) for line in stdout.decode().splitlines()]
        return [entry['url'] for entry in entries if self._is_short(entry)]

    async def feed(self) -> list[str]:
        page = await self._http.get(self.FEED_URL)
        page.raise_for_status()
        sequence = self.SEQUENCE_PATTERN.search(page.text)
        if sequence is None:
            msg = 'YouTube Shorts page opened no feed'
            raise RuntimeError(msg)

        response = await self._http.post(
            self.SEQUENCE_URL,
            json={'context': {'client': self.WEB_CLIENT}, 'sequenceParams': sequence.group(1)},
        )
        response.raise_for_status()
        entries = response.json().get('entries', [])
        if not entries:
            msg = 'YouTube Shorts feed came back empty'
            raise RuntimeError(msg)
        return [
            self.SHORT_URL.format(video_id=entry['command']['reelWatchEndpoint']['videoId'])
            for entry in entries
        ]

    @classmethod
    def _is_short(cls, entry: dict[str, Any]) -> bool:
        # A live stream has no duration.
        duration = entry.get('duration')
        return duration is not None and duration <= cls.MAX_DURATION_SECONDS
