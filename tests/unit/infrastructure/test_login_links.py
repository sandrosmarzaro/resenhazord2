import asyncio
import re
from dataclasses import replace

import fakeredis
import pytest

from bot.domain.models.people.member_session import MemberRole, MemberSession
from bot.infrastructure.access.login_links import LoginLinks, TooManyLinksError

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

        # The clock may tick between the two commands.
        assert await redis.ttl(f'login:{token}') in (299, 300)

    @pytest.mark.anyio
    async def test_a_token_has_no_character_a_chat_reads_as_formatting(self, redis):
        token = await LoginLinks(redis).create(SESSION)

        assert re.fullmatch(r'[0-9a-f]{64}', token)


class TestLimit:
    @pytest.mark.anyio
    async def test_a_fourth_link_in_ten_minutes_is_refused(self, redis):
        links = LoginLinks(redis)
        for _ in range(3):
            await links.create(SESSION)

        with pytest.raises(TooManyLinksError):
            await links.create(SESSION)

        assert await redis.ttl(f'login_count:{SESSION.sub}') in (599, 600)

    @pytest.mark.anyio
    async def test_another_person_still_gets_a_link(self, redis):
        links = LoginLinks(redis)
        for _ in range(3):
            await links.create(SESSION)

        assert await links.create(replace(SESSION, sub='discord:1'))
