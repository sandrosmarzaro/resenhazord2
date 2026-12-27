import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from bot.application.announcements.announcement_audience import (
    AnnouncementAudience,
    AudienceUnavailableError,
)
from bot.application.announcements.announcement_route import AnnouncementRoute
from bot.application.announcements.announcements import (
    AnnouncementNotSentError,
    Announcements,
    NobodyToTellError,
)
from bot.application.announcements.announcer import Announcer
from bot.domain.models.chats.announcement import Announcement, AnnouncementStatus, Target
from bot.domain.models.command.config import Platform
from bot.infrastructure.announcements.announcement_store import SqlAnnouncementStore
from bot.infrastructure.announcements.audience_store import SqlAudienceStore
from bot.infrastructure.announcements.subscriber_store import SqlSubscriberStore

ID = UUID(int=7)
DRAFT = Announcement(ID, 'Oi', (Platform.WHATSAPP, Platform.DISCORD))


def target(number, platform):
    return Target(UUID(int=number), platform, str(number))


GROUPS = {
    Platform.WHATSAPP: [
        (target(1, Platform.WHATSAPP), True),
        (target(2, Platform.WHATSAPP), False),
    ],
    Platform.DISCORD: [
        (target(11, Platform.DISCORD), True),
        (target(12, Platform.DISCORD), True),
        (target(21, Platform.DISCORD), True),
        (target(22, Platform.DISCORD), False),
        (target(31, Platform.DISCORD), True),
    ],
}


@pytest.fixture
def groups(mocker):
    store = mocker.create_autospec(SqlAudienceStore, instance=True)
    store.groups.side_effect = GROUPS.get
    return store


@pytest.fixture
def servers(mocker):
    # The last channel is gone, so nobody knows its server.
    return mocker.AsyncMock(return_value={'11': 'a', '12': 'a', '21': 'b', '22': 'b'})


@pytest.fixture
def store(mocker):
    store = mocker.create_autospec(SqlAnnouncementStore, instance=True)
    store.find.return_value = DRAFT
    store.send.return_value = store.resume.return_value = True
    return store


@pytest.fixture
def announcer(mocker):
    return mocker.create_autospec(Announcer, instance=True)


@pytest.fixture
def announcements(mocker, store, groups, servers, announcer):
    announcements = Announcements(store, AnnouncementAudience(groups), announcer)
    route = mocker.Mock(AnnouncementRoute)
    announcements.register(Platform.WHATSAPP, route)
    announcements.register(Platform.DISCORD, route, servers)
    return announcements


class TestAudience:
    @pytest.mark.anyio
    async def test_leaves_out_who_turned_it_off_and_gives_a_server_one(self, announcements):
        targets = await announcements.audience.of([Platform.WHATSAPP, Platform.DISCORD])

        assert [found.native_id for found in targets] == ['1', '11']

    @pytest.mark.anyio
    async def test_reach_says_which_platform_did_not_answer(self, announcements, servers):
        assert await announcements.audience.reach() == {Platform.WHATSAPP: 1, Platform.DISCORD: 1}

        servers.side_effect = OSError

        assert await announcements.audience.reach() == {
            Platform.WHATSAPP: 1,
            Platform.DISCORD: None,
        }

    @pytest.mark.anyio
    async def test_a_platform_that_is_not_connected_has_no_audience(self, announcements):
        with pytest.raises(AudienceUnavailableError):
            await announcements.audience.of([Platform.TELEGRAM])


class TestSend:
    @pytest.mark.anyio
    async def test_a_draft_starts_with_its_audience(self, announcements, store, announcer):
        await announcements.send('owner', ID)

        actor, draft, targets = store.send.await_args.args
        assert (actor, draft) == ('owner', DRAFT)
        assert targets == [target(1, Platform.WHATSAPP), target(11, Platform.DISCORD)]
        announcer.wake.assert_called_once_with()

    @pytest.mark.anyio
    async def test_a_stopped_one_goes_on_with_the_same_chats(self, announcements, store, announcer):
        store.find.return_value = Announcement(ID, 'Oi', (), AnnouncementStatus.STOPPED)

        await announcements.send('owner', ID)

        store.resume.assert_awaited_once_with('owner', ID)
        store.send.assert_not_awaited()
        announcer.wake.assert_called_once_with()

    @pytest.mark.anyio
    @pytest.mark.parametrize('found', [None, Announcement(ID, 'Oi', (), AnnouncementStatus.DONE)])
    async def test_one_that_is_gone_or_done_is_refused(
        self, announcements, store, announcer, found
    ):
        store.find.return_value = found

        with pytest.raises(AnnouncementNotSentError):
            await announcements.send('owner', ID)

        announcer.wake.assert_not_called()

    @pytest.mark.anyio
    async def test_without_anyone_to_tell_it_does_not_start(self, announcements, store, groups):
        groups.groups.side_effect = None
        groups.groups.return_value = []

        with pytest.raises(NobodyToTellError):
            await announcements.send('owner', ID)

        store.send.assert_not_awaited()


def scheduled(delta):
    moment = datetime.now(UTC) + delta
    return Announcement(
        ID, 'Oi', (Platform.WHATSAPP,), AnnouncementStatus.SCHEDULED, scheduled_for=moment
    )


class TestSubscribers:
    @pytest.mark.anyio
    async def test_get_it_along_with_the_groups(self, mocker, groups):
        person = Target(UUID(int=99), Platform.WHATSAPP, '')
        subscribers = mocker.create_autospec(SqlSubscriberStore, instance=True)
        subscribers.targets.return_value = [person]
        audience = AnnouncementAudience(groups, subscribers)
        audience.register(Platform.WHATSAPP)

        found = await audience.of([Platform.WHATSAPP])

        assert found == [target(1, Platform.WHATSAPP), person]
        subscribers.targets.assert_awaited_once_with(Platform.WHATSAPP)


class TestRetract:
    @pytest.mark.anyio
    async def test_wakes_who_deletes(self, announcements, store, announcer):
        store.retract.return_value = True

        assert await announcements.retract('owner', ID)

        store.retract.assert_awaited_once_with('owner', ID)
        announcer.wake.assert_called_once_with()


class TestSchedule:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.fixture
    async def start(self, announcements, store):
        """Runs with these answers of the store, until something happens."""
        tasks = []

        async def start(happened, *answers):
            store.scheduled.side_effect = [*answers, *[[]] * 9]
            known = {
                one.id: one for answer in answers if isinstance(answer, list) for one in answer
            }
            store.find.side_effect = known.get
            tasks.append(asyncio.create_task(announcements.run()))
            await asyncio.wait_for(happened.wait(), 2)

        yield start
        for task in tasks:
            task.cancel()

    @staticmethod
    def happens(call):
        happened = asyncio.Event()

        def answer(*_args):
            happened.set()
            return True

        call.side_effect = answer
        return happened

    @staticmethod
    def sent(store):
        return [call.args[:2] for call in store.send.await_args_list]

    @pytest.mark.anyio
    async def test_what_is_due_starts(self, start, store, announcer):
        due = scheduled(timedelta(seconds=-1))

        await start(self.happens(announcer.wake), [due])

        assert self.sent(store) == [(Announcer.ACTOR, due)]

    @pytest.mark.anyio
    async def test_waits_for_the_moment(self, start, store):
        soon = scheduled(timedelta(milliseconds=40))

        await start(self.happens(store.send), [soon], [soon])

        assert datetime.now(UTC) >= soon.scheduled_for
        assert self.sent(store) == [(Announcer.ACTOR, soon)]

    @pytest.mark.anyio
    async def test_a_new_one_is_seen_while_waiting(self, announcements, store):
        later, due = scheduled(timedelta(hours=1)), scheduled(timedelta(seconds=-1))
        store.find.return_value = due
        listed, happened = asyncio.Event(), self.happens(store.send)
        answers = [[later], [due]]

        async def answer():
            listed.set()
            return answers.pop(0) if answers else []

        store.scheduled.side_effect = answer
        running = asyncio.create_task(announcements.run())
        await asyncio.wait_for(listed.wait(), 2)

        await announcements.schedule('owner', ID, due.scheduled_for)
        await asyncio.wait_for(happened.wait(), 2)
        running.cancel()

        store.schedule.assert_awaited_once_with('owner', ID, due.scheduled_for)
        assert self.sent(store) == [(Announcer.ACTOR, due)]

    @pytest.mark.anyio
    async def test_starts_only_as_it_was_scheduled(self, start, store):
        due = scheduled(timedelta(seconds=-1))

        await start(self.happens(store.send), [due])

        # Not read again, so the store refuses it when it isn't this one anymore.
        store.find.assert_not_awaited()
        assert self.sent(store) == [(Announcer.ACTOR, due)]

    @pytest.mark.anyio
    async def test_without_an_audience_it_is_a_draft_again(self, start, store, groups):
        groups.groups.side_effect = None
        groups.groups.return_value = []

        await start(self.happens(store.schedule), [scheduled(timedelta(seconds=-1))])

        store.schedule.assert_awaited_once_with(Announcer.ACTOR, ID, None)

    @pytest.mark.anyio
    async def test_a_platform_that_is_away_does_not_hold_the_others(self, start, store):
        due = scheduled(timedelta(seconds=-1))
        away = replace(due, id=UUID(int=8), platforms=(Platform.TELEGRAM,))

        await start(self.happens(store.send), [away, due])

        assert self.sent(store) == [(Announcer.ACTOR, due)]

    @pytest.mark.anyio
    async def test_what_could_not_start_is_tried_again(self, start, store, groups, mocker):
        mocker.patch.object(Announcements, 'RETRY_SECONDS', 0.01)
        due = scheduled(timedelta(seconds=-1))
        groups.groups.side_effect = [OSError, GROUPS[Platform.WHATSAPP]]

        await start(self.happens(store.send), [due], [due])

        assert self.sent(store) == [(Announcer.ACTOR, due)]

    @pytest.mark.anyio
    async def test_tries_again_after_the_database_comes_back(self, start, store, mocker):
        mocker.patch.object(Announcements, 'RETRY_SECONDS', 0.01)
        due = scheduled(timedelta(seconds=-1))

        await start(self.happens(store.send), OSError(), [due])

        assert self.sent(store) == [(Announcer.ACTOR, due)]
