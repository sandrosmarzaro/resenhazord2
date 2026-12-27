import pytest

from bot.domain.services.cinema.movie_ratings import MovieRatings
from tests.wiring import wired


class TestOf:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('item', 'ratings'), [({'id': 1, 'vote_average': 8.7}, {'tmdb': '8.7'}), ({'id': 1}, {})]
    )
    async def test_without_omdb_only_the_tmdb_average_counts(self, item, ratings):
        service = wired(MovieRatings, tmdb_api_key='key', omdb_api_key='key')

        assert await service.of('movie', item, only_tmdb=True) == ratings

    @pytest.mark.anyio
    async def test_a_title_that_omdb_lacks_keeps_the_tmdb_average(self, respx_mock):
        service = wired(MovieRatings, tmdb_api_key='key', omdb_api_key='key')
        respx_mock.get(url__regex=r'.*/movie/1/external_ids.*').respond(json={'imdb_id': None})

        found = await service.of('movie', {'id': 1, 'vote_average': 8.7}, only_tmdb=False)

        assert found == {'tmdb': '8.7'}
