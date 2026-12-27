from datetime import datetime

import pytest

from bot.application.announcements.announcement_pace import (
    SessionLostError,
    SteadyPace,
    WhatsAppPace,
)
from bot.domain.models.chats.link_state import LinkState, LinkStatus

HOUR = 3600


@pytest.fixture
def tried(mocker):
    return mocker.AsyncMock(return_value=0)


@pytest.fixture
def pace_at(mocker, tried):
    def build(hour, status=LinkStatus.OPEN):
        link = mocker.AsyncMock(return_value=LinkState(status=status))
        return WhatsAppPace(tried, link, lambda zone: datetime(2026, 12, 27, hour, tzinfo=zone))

    return build


class TestWhatsAppPace:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('hour', 'seconds'), [(7, 2 * HOUR), (9, 0), (20, 0), (21, 12 * HOUR), (23, 10 * HOUR)]
    )
    async def test_sends_only_in_the_day(self, pace_at, hour, seconds):
        assert await pace_at(hour).hold() == seconds

    @pytest.mark.anyio
    @pytest.mark.parametrize(('count', 'seconds'), [(99, 0), (100, 23 * HOUR)])
    async def test_the_rest_waits_for_tomorrow_after_a_hundred(
        self, pace_at, tried, count, seconds
    ):
        tried.return_value = count

        assert await pace_at(10).hold() == seconds

        [midnight] = tried.await_args.args
        assert (midnight.day, midnight.hour, str(midnight.tzinfo)) == (27, 0, 'America/Sao_Paulo')

    @pytest.mark.anyio
    @pytest.mark.parametrize('status', [LinkStatus.LOST, LinkStatus.PAIRING])
    async def test_nothing_leaves_without_a_session(self, pace_at, status):
        pace = pace_at(10, status)

        with pytest.raises(SessionLostError):
            await pace.hold()

    @pytest.mark.anyio
    async def test_goes_on_when_nobody_can_tell_the_session(self, tried):
        pace = WhatsAppPace(tried, None, lambda zone: datetime(2026, 12, 27, 10, tzinfo=zone))

        assert await pace.hold() == 0

    def test_rests_between_15_and_45_seconds(self, pace_at):
        pauses = [pace_at(10).pause() for _ in range(200)]

        assert min(pauses) >= 15
        assert max(pauses) <= 45
        assert len(set(pauses)) > 1


class TestSteadyPace:
    @pytest.mark.anyio
    async def test_only_rests_a_second(self):
        assert (await SteadyPace().hold(), SteadyPace().pause()) == (0, 1)
