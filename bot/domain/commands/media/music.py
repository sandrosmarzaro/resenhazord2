import random
import unicodedata
from collections.abc import Iterable
from typing import Any

import httpx
import structlog

from bot.data.media.deezer_genres import DEEZER_GENRES
from bot.data.media.music_genres import MUSIC_GENRES
from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import (
    ArgType,
    Category,
    CommandConfig,
    Flag,
    ParsedCommand,
    Platform,
)
from bot.domain.models.contents.audio_content import AudioContent
from bot.domain.models.contents.media_source import MediaUrl
from bot.domain.models.contents.message import BotMessage
from bot.domain.shared.transient_errors import is_transient
from bot.ports.outside.http_port import HttpPort

logger = structlog.get_logger()


class MusicCommand(Command):
    DEEZER_CHART_URL = 'https://api.deezer.com/chart'
    JAMENDO_TRACKS_URL = 'https://api.jamendo.com/v3.0/tracks/'
    TRACK_LIMIT = 200
    JAMENDO_IMAGE_SIZE = 500

    def __init__(self, http: HttpPort, jamendo_client_id: str = '') -> None:
        super().__init__()
        self._http = http
        self._jamendo_client_id = jamendo_client_id

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='música',
            aliases=['music'],
            flags=['free', Flag.SHOW, Flag.DM],
            args=ArgType.OPTIONAL,
            args_label='gênero',
            category=Category.DOWNLOAD,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return (
            'Receba um preview de música popular (Deezer)'
            ' ou use "free" para músicas completas gratuitas (Jamendo).'
        )

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        try:
            if 'free' in parsed.flags:
                return await self._run_jamendo(data, parsed)
            return await self._run_deezer(data, parsed)
        except httpx.HTTPStatusError as error:
            if is_transient(error):
                raise
            # Only the status: the error's message carries the URL, Jamendo's client_id in it.
            status = error.response.status_code
            logger.warning('upstream_failed', upstream='deezer/jamendo', status=status)
        except Exception as error:
            if is_transient(error):
                raise
            logger.exception('upstream_failed', upstream='deezer/jamendo')
        return [Reply.to(data).text('Ops, não consegui buscar música agora! 🎵')]

    async def _run_deezer(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        genre = self._parse_deezer_genre(parsed.rest)
        if genre is None:
            return [self._unknown_genre_reply(data, DEEZER_GENRES)]
        tag, genre_id = genre

        res = await self._http.get(
            f'{self.DEEZER_CHART_URL}/{genre_id}/tracks',
            params={'limit': self.TRACK_LIMIT},
        )
        res.raise_for_status()
        tracks: list[dict[str, Any]] = res.json().get('data') or []
        if not tracks:
            return [Reply.to(data).text('Não encontrei músicas desse gênero. Tenta outro! 🎵')]

        track = random.choice(tracks)
        duration = self._format_duration(track['duration'])
        caption = (
            f'🎵 *{track["title"]}*\n'
            f'👨\u200d🦱 _{track["artist"]["name"]}_\n'
            f'\n📚 {track["album"]["title"]}\n'
            f'🧬 {tag}\n'
            f'⏱️ {duration}'
        )

        return [
            Reply.to(data).image(track['album']['cover_medium'], caption),
            Reply.to(data).send(AudioContent(MediaUrl(track['preview']))),
        ]

    async def _run_jamendo(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        genre = self._parse_jamendo_genre(parsed.rest)
        if genre is None:
            return [self._unknown_genre_reply(data, MUSIC_GENRES)]

        res = await self._http.get(
            self.JAMENDO_TRACKS_URL,
            params={
                'client_id': self._jamendo_client_id,
                'format': 'json',
                'limit': self.TRACK_LIMIT,
                'tags': genre,
                'order': 'popularity_total',
                'imagesize': self.JAMENDO_IMAGE_SIZE,
                'audioformat': 'mp32',
            },
        )
        res.raise_for_status()
        tracks: list[dict[str, Any]] = res.json().get('results') or []
        if not tracks:
            return [Reply.to(data).text('Não encontrei músicas desse gênero. Tenta outro! 🎵')]

        track = random.choice(tracks)
        duration = self._format_duration(track['duration'])
        caption = (
            f'🎵 *{track["name"]}*\n'
            f'👨\u200d🦱 _{track["artist_name"]}_\n'
            f'\n📚 {track["album_name"]}\n'
            f'🧬 {genre}\n'
            f'⏱️ {duration}\n'
            f'📅 {track["releasedate"]}'
        )

        return [
            Reply.to(data).image(track['image'], caption),
            Reply.to(data).send(AudioContent(MediaUrl(track['audio']))),
        ]

    @staticmethod
    def _parse_deezer_genre(rest: str) -> tuple[str, int] | None:
        genre = MusicCommand._normalize_genre(rest)
        if not genre:
            return 'all', 0
        if genre not in DEEZER_GENRES:
            return None
        return genre, DEEZER_GENRES[genre]

    @staticmethod
    def _parse_jamendo_genre(rest: str) -> str | None:
        genre = MusicCommand._normalize_genre(rest)
        if not genre:
            return random.choice(MUSIC_GENRES)
        return genre if genre in MUSIC_GENRES else None

    @staticmethod
    def _normalize_genre(rest: str) -> str:
        decomposed = unicodedata.normalize('NFKD', rest.lower())
        return ''.join(c for c in decomposed if c.isalnum() and not unicodedata.combining(c))

    @staticmethod
    def _unknown_genre_reply(data: CommandData, genres: Iterable[str]) -> BotMessage:
        known = ', '.join(sorted(set(genres)))
        return Reply.to(data).text(f'Não conheço esse gênero! 🎵\n\nTenta um destes: {known}')

    @staticmethod
    def _format_duration(seconds: int) -> str:
        mins = seconds // 60
        secs = seconds % 60
        return f'{mins}:{secs:02d}'
