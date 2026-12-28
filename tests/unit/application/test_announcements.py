import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from bot.application.announcements.announcement_audience import (
    AnnouncementAudience,
    AudienceUnavailableError,
)
from bot.application.announcements.announcement_launcher import (
    AnnouncementNotSentError,
    NobodyToTellError,
)
from bot.application.announcements.announcement_route import AnnouncementRoute
from bot.application.announcements.announcements import Announcements
from bot.application.announcements.announcer import Announcer
from bot.composition.announcements import announcement_stores
from bot.domain.models.chats.announcement import Announcement, AnnouncementStatus, Target
from bot.domain.models.command.config import Platform
from bot.infrastructure.announcements.audience_store import SqlAudienceStore
from bot.infrastructure.announcements.subscriber_store import SqlSubscriberContacts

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
def stores(mocker):
    stores = mocker.create_autospec(announcement_stores())
    stores.reader.find.return_value = DRAFT
    stores.starts.send.return_value = stores.starts.resume.return_value = True
    return stores


@pytest.fixture
def announcer(mocker):
    return mocker.create_autospec(Announcer, instance=True)


@pytest.fixture
def announcements(mocker, stores, groups, servers, announcer):
    announcements = Announcements(stores, AnnouncementAudience(groups), announcer)
    route = AnnouncementRoute(mocker.Mock(), mocker.Mock(), mocker.Mock(), mocker.Mock())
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
    async def test_a_draft_starts_with_its_audience(self, announcements, stores, announcer):
        await announcements.launcher.send('owner', ID)

        actor, draft, targets = stores.starts.send.await_args.args
        assert (actor, draft) == ('owner', DRAFT)
        assert targets == [target(1, Platform.WHATSAPP), target(11, Platform.DISCORD)]
        announcer.wake.assert_called_once_with()

    @pytest.mark.anyio
    async def test_a_stopped_one_goes_on_with_the_same_chats(
        self, announcements, stores, announcer
    ):
        stores.reader.find.return_value = Announcement(ID, 'Oi', (), AnnouncementStatus.STOPPED)

        await announcements.launcher.send('owner', ID)

        stores.starts.resume.assert_awaited_once_with('owner', ID)
        stores.starts.send.assert_not_awaited()
        announcer.wake.assert_called_once_with()

    @pytest.mark.anyio
    @pytest.mark.parametrize('found', [None, Announcement(ID, 'Oi', (), AnnouncementStatus.DONE)])
    async def test_one_that_is_gone_or_done_is_refused(
        self, announcements, stores, announcer, found
    ):
        stores.reader.find.return_value = found

        with pytest.raises(AnnouncementNotSentError):
            await announcements.launcher.send('owner', ID)

        announcer.wake.assert_not_called()

    @pytest.mark.anyio
    async def test_without_anyone_to_tell_it_does_not_start(self, announcements, stores, groups):
        groups.groups.side_effect = None
        groups.groups.return_value = []

        with pytest.raises(NobodyToTellError):
            await announcements.launcher.send('owner', ID)

        stores.starts.send.assert_not_awaited()


def scheduled(delta):
    moment = datetime.now(UTC) + delta
    return Announcement(
        ID, 'Oi', (Platform.WHATSAPP,), AnnouncementStatus.SCHEDULED, scheduled_for=moment
    )


class TestSubscribers:
    @pytest.mark.anyio
    async def test_get_it_along_with_the_groups(self, mocker, groups):
        person = Target(UUID(int=99), Platform.WHATSAPP, '')
        subscribers = mocker.create_autospec(SqlSubscriberContacts, instance=True)
        subscribers.targets.return_value = [person]
        audience = AnnouncementAudience(groups, subscribers)
        audience.register(Platform.WHATSAPP)

        found = await audience.of([Platform.WHATSAPP])

        assert found == [target(1, Platform.WHATSAPP), person]
        subscribers.targets.assert_awaited_once_with(Platform.WHATSAPP)


class TestRetract:
    @pytest.mark.anyio
    async def test_wakes_who_deletes(self, announcements, stores, announcer):
        stores.ends.retract.return_value = True

        assert await announcements.retract('owner', ID)

        stores.ends.retract.assert_awaited_once_with('owner', ID)
        announcer.wake.assert_called_once_with()


class TestSchedule:
    @pytest.fixture
    def anyio_backend(self):
        return 'asyncio'

    @pytest.fixture
    async def start(self, announcements, stores):
        """Runs with these answers of the stores, until something happens."""
        tasks = []

        async def start(happened, *answers):
            stores.reader.scheduled.side_effect = [*answers, *[[]] * 9]
            known = {
                one.id: one for answer in answers if isinstance(answer, list) for one in answer
            }
            stores.reader.find.side_effect = known.get
            tasks.append(asyncio.create_task(announcements.calendar.run()))
            await asyncio.wait_for(happened.wait(), 30)

        yield start
        for task in tasks:
            task.cancel()

    @staticmethod
    def happens(call):
        happened = asyncio.Event()

        def answer(*_args, **_kwargs):
            happened.set()
            return True

        call.side_effect = answer
        return happened

    @staticmethod
    def sent(stores):
        return [call.args[:2] for call in stores.starts.send.await_args_list]

    @pytest.mark.anyio
    async def test_what_is_due_starts(self, start, stores, announcer):
        due = scheduled(timedelta(seconds=-1))

        await start(self.happens(announcer.wake), [due])

        assert self.sent(stores) == [(Announcer.ACTOR, due)]

    @pytest.mark.anyio
    async def test_waits_for_the_moment(self, start, stores):
        soon = scheduled(timedelta(milliseconds=40))

        await start(self.happens(stores.starts.send), [soon], [soon])

        assert datetime.now(UTC) >= soon.scheduled_for
        assert self.sent(stores) == [(Announcer.ACTOR, soon)]

    @pytest.mark.anyio
    async def test_a_new_one_is_seen_while_waiting(self, announcements, stores):
        later, due = scheduled(timedelta(hours=1)), scheduled(timedelta(seconds=-1))
        stores.reader.find.return_value = due
        listed, happened = asyncio.Event(), self.happens(stores.starts.send)
        answers = [[later], [due]]

        async def answer():
            listed.set()
            return answers.pop(0) if answers else []

        stores.reader.scheduled.side_effect = answer
        running = asyncio.create_task(announcements.calendar.run())
        await asyncio.wait_for(listed.wait(), 2)

        await announcements.calendar.schedule('owner', ID, due.scheduled_for)
        await asyncio.wait_for(happened.wait(), 30)
        running.cancel()

        stores.starts.schedule.assert_awaited_once_with('owner', ID, due.scheduled_for)
        assert self.sent(stores) == [(Announcer.ACTOR, due)]

    @pytest.mark.anyio
    async def test_starts_only_as_it_was_scheduled(self, start, stores):
        due = scheduled(timedelta(seconds=-1))

        await start(self.happens(stores.starts.send), [due])

        # Not read again, so the store refuses it when it isn't this one anymore.
        stores.reader.find.assert_not_awaited()
        assert self.sent(stores) == [(Announcer.ACTOR, due)]

    @pytest.mark.anyio
    async def test_without_an_audience_it_is_a_draft_again(self, start, stores, groups):
        groups.groups.side_effect = None
        groups.groups.return_value = []

        due = scheduled(timedelta(seconds=-1))

        await start(self.happens(stores.starts.schedule), [due])

        stores.starts.schedule.assert_awaited_once_with(
            Announcer.ACTOR, ID, None, was=due.scheduled_for
        )

    @pytest.mark.anyio
    async def test_a_platform_that_is_away_does_not_hold_the_others(self, start, stores):
        due = scheduled(timedelta(seconds=-1))
        away = replace(due, id=UUID(int=8), platforms=(Platform.TELEGRAM,))

        await start(self.happens(stores.starts.send), [away, due])

        assert self.sent(stores) == [(Announcer.ACTOR, due)]

    @pytest.mark.anyio
    async def test_what_could_not_start_is_tried_again(self, start, stores, groups, mocker):
        mocker.patch.object(Announcer, 'RETRY_SECONDS', 0.01)
        due = scheduled(timedelta(seconds=-1))
        groups.groups.side_effect = [OSError, GROUPS[Platform.WHATSAPP]]

        await start(self.happens(stores.starts.send), [due], [due])

        assert self.sent(stores) == [(Announcer.ACTOR, due)]

    @pytest.mark.anyio
    async def test_tries_again_after_the_database_comes_back(self, start, stores, mocker):
        mocker.patch.object(Announcer, 'RETRY_SECONDS', 0.01)
        due = scheduled(timedelta(seconds=-1))

        await start(self.happens(stores.starts.send), OSError(), [due])

        assert self.sent(stores) == [(Announcer.ACTOR, due)]
