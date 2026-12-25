import asyncio

import fakeredis
import pytest

from bot.domain.models.member_session import MemberRole, MemberSession
from bot.infrastructure.login_links import LoginLinks

SESSION = MemberSession(
    sub='5511999990000@s.whatsapp.net',
    chat='whatsapp:120363@g.us',
    role=MemberRole.MEMBER,
    login_at=1_800_000_000,
)


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def redis():
    return fakeredis.FakeAsyncRedis()


class TestRedeem:
    @pytest.mark.anyio
    async def test_a_link_token_gives_its_session(self, redis):
        links = LoginLinks(redis)
        token = await links.create(SESSION)

        assert await links.redeem(token) == SESSION

    @pytest.mark.anyio
    async def test_a_token_works_only_once(self, redis):
        links = LoginLinks(redis)
        token = await links.create(SESSION)
        await links.redeem(token)

        assert await links.redeem(token) is None

    @pytest.mark.anyio
    async def test_only_one_of_two_simultaneous_uses_gets_the_session(self, redis):
        links = LoginLinks(redis)
        token = await links.create(SESSION)

        results = await asyncio.gather(links.redeem(token), links.redeem(token))

        assert sorted(results, key=bool) == [None, SESSION]

    @pytest.mark.anyio
    async def test_an_unknown_token_gives_nothing(self, redis):
        assert await LoginLinks(redis).redeem('nope') is None


class TestCreate:
    @pytest.mark.anyio
    async def test_a_token_expires_after_five_minutes(self, redis):
        token = await LoginLinks(redis).create(SESSION)

        assert await redis.ttl(f'login:{token}') == 300
