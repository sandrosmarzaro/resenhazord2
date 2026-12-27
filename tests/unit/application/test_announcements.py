import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from bot.application.announcement_audience import AnnouncementAudience, AudienceUnavailableError
from bot.application.announcements import (
    AnnouncementNotSentError,
    Announcements,
    NobodyToTellError,
)
from bot.application.announcer import AnnouncementRoute, Announcer
from bot.domain.commands.base import Platform
from bot.domain.models.announcement import Announcement, AnnouncementStatus, Target
from bot.infrastructure.announcement_store import SqlAnnouncementStore
from bot.infrastructure.audience_store import SqlAudienceStore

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
        assert (actor, draft, len(targets)) == ('owner', DRAFT, 2)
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
    async def run(self, announcements, store):
        """Runs until the store was asked for the next one this many times."""
        tasks = []

        async def run(*answers):
            asked = asyncio.Event()
            left = list(answers)

            async def next_scheduled():
                answer = left.pop(0) if left else None
                if not left:
                    asked.set()
                if isinstance(answer, Exception):
                    raise answer
                return answer

            store.next_scheduled.side_effect = next_scheduled
            tasks.append(asyncio.create_task(announcements.run()))
            await asyncio.wait_for(asked.wait(), 2)

        yield run
        for task in tasks:
            task.cancel()

    @pytest.mark.anyio
    async def test_what_is_due_starts(self, run, store, announcer):
        due = scheduled(timedelta(seconds=-1))
        store.find.return_value = due

        await run(due, None)

        actor, announcement, _ = store.send.await_args.args
        assert (actor, announcement) == (Announcer.ACTOR, due)
        announcer.wake.assert_called_once_with()

    @pytest.mark.anyio
    async def test_waits_for_the_moment(self, run, store):
        soon = scheduled(timedelta(milliseconds=40))
        store.find.return_value = soon

        await run(soon, soon, None)

        store.send.assert_awaited_once()

    @pytest.mark.anyio
    async def test_a_new_one_is_seen_while_waiting(self, announcements, run, store):
        await run(scheduled(timedelta(hours=1)))
        due = scheduled(timedelta(seconds=-1))
        store.find.return_value = due
        done = asyncio.Event()
        answers = [due]

        async def next_scheduled():
            if answers:
                return answers.pop()
            done.set()
            return None

        store.next_scheduled.side_effect = next_scheduled

        await announcements.schedule('owner', ID, due.scheduled_for)
        await asyncio.wait_for(done.wait(), 2)

        store.schedule.assert_awaited_once_with('owner', ID, due.scheduled_for)
        store.send.assert_awaited_once()

    @pytest.mark.anyio
    async def test_without_an_audience_it_is_a_draft_again(self, run, store, groups):
        groups.groups.side_effect = None
        groups.groups.return_value = []
        due = scheduled(timedelta(seconds=-1))
        store.find.return_value = due

        await run(due, None)

        store.schedule.assert_awaited_once_with(Announcer.ACTOR, ID, None)

    @pytest.mark.anyio
    async def test_tries_again_after_the_database_comes_back(
        self, announcements, run, store, mocker
    ):
        mocker.patch.object(Announcements, 'RETRY_SECONDS', 0.01)
        due = scheduled(timedelta(seconds=-1))
        store.find.return_value = due

        await run(OSError(), due, None)

        store.send.assert_awaited_once()
