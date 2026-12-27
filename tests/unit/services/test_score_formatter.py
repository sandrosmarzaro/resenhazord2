from datetime import UTC, datetime

import pytest

from bot.domain.services.football.score_formatter import (
    format_date_label,
    is_within_upcoming_window,
)

_UPCOMING_WINDOW_HOURS = 6


@pytest.fixture
def evening_in_brazil(mocker):
    instant = datetime(2026, 10, 24, 23, 0, tzinfo=UTC)
    clock = mocker.patch('bot.domain.services.football.score_formatter.datetime', wraps=datetime)
    clock.now.side_effect = instant.astimezone


class TestUpcomingWindow:
    @pytest.mark.usefixtures('evening_in_brazil')
    def test_kickoff_later_tonight_in_brazilian_time_is_upcoming(self):
        assert is_within_upcoming_window('21:30', _UPCOMING_WINDOW_HOURS) is True

    @pytest.mark.usefixtures('evening_in_brazil')
    def test_kickoff_tomorrow_afternoon_is_outside_the_window(self):
        assert is_within_upcoming_window('16:00', _UPCOMING_WINDOW_HOURS) is False

    @pytest.mark.parametrize('match_time', ['', "45'", 'FT'])
    def test_a_time_that_is_not_a_kickoff_is_outside_the_window(self, match_time):
        assert is_within_upcoming_window(match_time, _UPCOMING_WINDOW_HOURS) is False


class TestDateLabel:
    @pytest.mark.usefixtures('evening_in_brazil')
    def test_kickoff_later_tonight_is_today_in_brazil(self):
        assert format_date_label('21:30') == 'Hoje'

    @pytest.mark.usefixtures('evening_in_brazil')
    def test_kickoff_after_midnight_is_tomorrow(self):
        assert format_date_label('00:30') == 'Amanhã'
