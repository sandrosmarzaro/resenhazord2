import random
from typing import ClassVar

from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import (
    Category,
    CommandConfig,
    Flag,
    OptionDef,
    ParsedCommand,
    Platform,
)
from bot.domain.models.contents.message import BotMessage
from bot.domain.services.cinema.movie_ratings import MovieRatings
from bot.ports.outside.http_port import HttpPort


class MovieSeriesCommand(Command):
    MAX_PAGE = 25
    TMDB_LAST_PAGE: ClassVar[int] = 500
    ITEMS_PER_PAGE = 20
    POSTER_SIZE = 'w500'
    MOVIE_NAMES: frozenset[str] = frozenset({'filme', 'movie'})
    TMDB_BASE_URL: str = 'https://api.themoviedb.org/3'
    # TMDB's own top_rated list lets titles with a few hundred votes lead it.
    TOP_MIN_VOTES: ClassVar[frozendict[str, int]] = frozendict({'movie': 5000, 'tv': 1000})

    def __init__(self, http: HttpPort, ratings: MovieRatings, *, tmdb_api_key: str = '') -> None:
        super().__init__()
        self._http = http
        self._tmdb_api_key = tmdb_api_key
        self._ratings = ratings

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='filme',
            aliases=['série', 'movie', 'series'],
            options=[
                OptionDef(name='pop', pattern=r'pop(?:\s?\d+)?'),
                OptionDef(name='top', pattern=r'top\s?\d+'),
            ],
            flags=[Flag.SHOW, Flag.DM, 'tmdb'],
            category=Category.RANDOM,
            platforms=[Platform.ALL],
        )

    @property
    def menu_description(self) -> str:
        return 'Receba um filme ou série aleatório. Use top<N> ou pop<N> para limitar o ranking.'

    async def execute(self, data: CommandData, parsed: ParsedCommand) -> list[BotMessage]:
        media_type = 'movie' if parsed.command_name in self.MOVIE_NAMES else 'tv'
        mode, max_page, rank_limit = self._resolve_query(parsed)

        page = random.randint(1, max_page)
        url, ranking = self._listing(media_type, mode)
        response = await self._http.get(
            url,
            params={'api_key': self._tmdb_api_key, 'language': 'pt-BR', 'page': page, **ranking},
        )
        response.raise_for_status()
        results = response.json()['results']

        if rank_limit and page == max_page:
            items_on_last_page = rank_limit - (max_page - 1) * self.ITEMS_PER_PAGE
            results = results[:items_on_last_page]

        item = random.choice(results)
        poster_url = f'https://image.tmdb.org/t/p/{self.POSTER_SIZE}{item["poster_path"]}'

        genres_names = await self._fetch_genres(media_type, item.get('genre_ids', []))
        year, name = self._extract_year_and_name(media_type, item)

        ratings = await self._ratings.of(media_type, item, only_tmdb='tmdb' in parsed.flags)
        caption = _caption(
            name=name,
            year=year,
            genres_names=genres_names,
            overview=item.get('overview', ''),
            ratings=ratings,
        )
        return [Reply.to(data).image(poster_url, caption)]

    def _resolve_query(self, parsed: ParsedCommand) -> tuple[str, int, int]:
        top_n = parsed.number('top')
        mode = 'top_rated' if top_n and 'pop' not in parsed.options else 'popular'
        rank_limit = parsed.number('pop') if mode == 'popular' else top_n
        if not rank_limit:
            return mode, self.MAX_PAGE, 0
        pages = (rank_limit + self.ITEMS_PER_PAGE - 1) // self.ITEMS_PER_PAGE
        return mode, min(pages, self.TMDB_LAST_PAGE), rank_limit

    def _listing(self, media_type: str, mode: str) -> tuple[str, dict[str, str | int]]:
        if mode == 'popular':
            return f'{self.TMDB_BASE_URL}/{media_type}/popular', {}
        ranking = {'sort_by': 'vote_average.desc', 'vote_count.gte': self.TOP_MIN_VOTES[media_type]}
        return f'{self.TMDB_BASE_URL}/discover/{media_type}', ranking

    async def _fetch_genres(self, media_type: str, genre_ids: list[int]) -> str:
        genres_url = f'https://api.themoviedb.org/3/genre/{media_type}/list'
        genres_resp = await self._http.get(
            genres_url, params={'api_key': self._tmdb_api_key, 'language': 'pt-BR'}
        )
        genres_resp.raise_for_status()
        genres = {g['id']: g['name'] for g in genres_resp.json()['genres']}
        return ', '.join(genres.get(gid, '?') for gid in genre_ids)

    @staticmethod
    def _extract_year_and_name(media_type: str, item: dict) -> tuple[str, str]:
        if media_type == 'movie':
            return (item.get('release_date') or '')[:4], item.get('title', '')
        return (item.get('first_air_date') or '')[:4], item.get('name', '')


def _caption(
    *, name: str, year: str, genres_names: str, overview: str, ratings: dict[str, str]
) -> str:
    lines: list[str] = [f'*{name}*']

    stats: list[str] = []
    if 'imdb' in ratings:
        stats.append(f'⭐ {ratings["imdb"]}')
    if 'rt' in ratings:
        stats.append(f'🍅 {ratings["rt"]}')
    if 'metacritic' in ratings:
        stats.append(f'🎬 {ratings["metacritic"]}')
    if 'tmdb' in ratings:
        stats.append(f'⭐ {ratings["tmdb"]}')
    if year:
        stats.append(f'📅 {year}')

    if stats:
        lines.append('   '.join(stats))

    if genres_names:
        lines.append(f'\n🧬 {genres_names}')

    if overview:
        lines.append(f'\n> {overview}')

    return '\n'.join(lines)
