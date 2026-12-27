import pytest
from fakeredis.aioredis import FakeRedis

from bot.infrastructure.access.visitor_limit import VisitorLimit
from bot.infrastructure.access.write_limit import Quota


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def limit():
    return VisitorLimit(FakeRedis())


async def _ask(limit: VisitorLimit, address: str, times: int) -> list[Quota | None]:
    return [await limit.refuses(address) for _ in range(times)]


class TestRefuses:
    @pytest.mark.anyio
    async def test_a_visitor_asks_ten_times_in_a_row(self, limit):
        answers = await _ask(limit, '203.0.113.9', 11)

        assert answers == [None] * 10 + [VisitorLimit.BURST]
        assert await limit.refuses('203.0.113.10') is None

    @pytest.mark.anyio
    async def test_a_visitor_has_a_limit_for_the_day(self, limit, mocker):
        mocker.patch.object(VisitorLimit, 'BURST', Quota('burst', writes=1000, seconds=600))

        answers = await _ask(limit, '203.0.113.9', 101)

        assert answers == [None] * 100 + [VisitorLimit.DAY]

    @pytest.mark.anyio
    async def test_who_is_refused_spends_nothing_of_the_others(self, limit, mocker):
        mocker.patch.object(VisitorLimit, 'SITE', Quota('site', writes=11, seconds=600))
        await _ask(limit, '203.0.113.9', 50)

        assert await _ask(limit, '203.0.113.10', 2) == [None, VisitorLimit.SITE]

    @pytest.mark.anyio
    async def test_the_addresses_of_one_ipv6_network_are_one_visitor(self, limit):
        await _ask(limit, '2001:db8:1:2::1', 10)

        assert await limit.refuses('2001:db8:1:2:ffff::9') == VisitorLimit.BURST
        assert await limit.refuses('2001:db8:1:3::1') is None


class TestChecks:
    @pytest.mark.anyio
    async def test_a_visitor_may_not_try_the_check_forever(self, limit):
        answers = [await limit.admits_check('203.0.113.9') for _ in range(21)]

        assert answers == [True] * 20 + [False]
