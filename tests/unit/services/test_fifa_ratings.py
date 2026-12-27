from datetime import timedelta

import httpx
import pytest

from bot.data.football.fifa_ratings import FIFA_RATINGS_URL
from bot.domain.exceptions import ExternalServiceError
from bot.domain.models.football import FifaPlayer
from bot.domain.services.football.fifa_ratings import FifaRatings
from tests.wiring import wired

_CARD = 'https://ratings-images-prod.pulse.ea.com/FC25/full/player-shields/en/209331.png'


def _item(first: str, last: str, overall: int, **overrides) -> dict:
    return {
        'firstName': first,
        'lastName': last,
        'commonName': None,
        'overallRating': overall,
        'shieldUrl': _CARD,
        **overrides,
    }


def _page(*items: dict) -> httpx.Response:
    return httpx.Response(200, json={'items': list(items), 'totalItems': len(items)})


@pytest.fixture
def ratings():
    return wired(FifaRatings)


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def strikers(respx_mock):
    return respx_mock.get(FIFA_RATINGS_URL, params={'position': '25'}).mock(
        return_value=_page(_item('Mohamed', 'Salah', 91), _item('Kylian', 'Mbappé', 90))
    )


class TestRolePools:
    @pytest.mark.anyio
    async def test_maps_the_best_men_of_each_position(self, ratings, strikers):
        pools = await ratings.role_pools({'ST'})

        assert pools['ST'][0] == FifaPlayer(name='Mohamed Salah', overall=91, card_url=_CARD)
        params = strikers.calls.last.request.url.params
        assert (params['gender'], params['limit']) == ('0', '100')

    @pytest.mark.anyio
    async def test_prefers_the_common_name(self, ratings, respx_mock):
        respx_mock.get(FIFA_RATINGS_URL, params={'position': '0'}).mock(
            return_value=_page(_item('Alisson', 'Ramses Becker', 89, commonName='Alisson'))
        )

        pools = await ratings.role_pools({'GK'})

        assert pools['GK'][0].name == 'Alisson'

    @pytest.mark.anyio
    async def test_drops_cards_outside_ea_hosts(self, ratings, respx_mock):
        tampered = _item('Tampered', 'Player', 80, shieldUrl='http://169.254.169.254/latest')
        respx_mock.get(FIFA_RATINGS_URL, params={'position': '25'}).mock(
            return_value=_page(tampered)
        )

        pools = await ratings.role_pools({'ST'})

        assert pools['ST'][0].card_url == ''

    @pytest.mark.anyio
    async def test_empty_position_is_an_upstream_failure(self, ratings, respx_mock):
        respx_mock.get(FIFA_RATINGS_URL, params={'position': '25'}).mock(return_value=_page())

        with pytest.raises(ExternalServiceError):
            await ratings.role_pools({'ST'})


class TestTop:
    @pytest.mark.anyio
    async def test_ranks_every_position_together(self, ratings, respx_mock):
        route = respx_mock.get(FIFA_RATINGS_URL).mock(
            return_value=_page(_item('Mohamed', 'Salah', 91))
        )

        players = await ratings.top()

        assert players[0].name == 'Mohamed Salah'
        assert 'position' not in route.calls.last.request.url.params


class TestCache:
    @pytest.mark.anyio
    async def test_reuses_a_position_within_ttl(self, ratings, strikers):
        await ratings.role_pools({'ST'})
        await ratings.role_pools({'ST'})

        assert strikers.call_count == 1

    @pytest.mark.anyio
    async def test_refetches_after_ttl(self, ratings, strikers, mocker):
        mocker.patch.object(FifaRatings, '_TTL', timedelta(0))

        await ratings.role_pools({'ST'})
        await ratings.role_pools({'ST'})

        assert strikers.call_count == 2
