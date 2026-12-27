from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import text

from bot.domain.models.chats.announcement import (
    Announcement,
    AnnouncementStatus,
    Attachment,
    DeliveryStatus,
    StopReason,
)
from bot.domain.models.chats.chat_config import ChatKey, ChatPolicy, ChatType
from bot.domain.models.command.config import Platform
from bot.domain.models.people.global_block import BlockKind, GlobalBlock
from bot.infrastructure.announcements.announcement_store import SqlAnnouncementStore
from bot.infrastructure.announcements.audience_store import SqlAudienceStore
from bot.infrastructure.announcements.contact_cipher import ContactCipher
from bot.infrastructure.announcements.delivery_store import SqlDeliveryStore
from bot.infrastructure.announcements.subscriber_store import SqlSubscriberStore
from bot.infrastructure.database.audit_store import SqlAuditStore
from bot.infrastructure.database.block_store import SqlBlockStore
from bot.infrastructure.database.chat_store import SqlChatStore
from bot.infrastructure.database.config_store import SqlConfigStore
from bot.infrastructure.database.database import Database
from bot.infrastructure.database.models import Base

ID = UUID(int=7)
DRAFT = Announcement(ID, 'Oi', (Platform.WHATSAPP,))
TABLES = 'chat, announcement, global_block, audit_entry, subscriber'


def group(native_id):
    return ChatKey(Platform.WHATSAPP, native_id, ChatType.GROUP)


@pytest.fixture
async def announcements(postgres_url):
    Database.reset()
    Database.configure(postgres_url)
    async with Database.engine().begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.execute(text(f'TRUNCATE {TABLES} CASCADE'))
    await SqlChatStore().replace(Platform.WHATSAPP, {'1@g.us': 'Resenha', '2@g.us': 'Bola'})
    yield SqlAnnouncementStore()
    await Database.close()


@pytest.fixture
def deliveries():
    return SqlDeliveryStore()


async def audience():
    groups = await SqlAudienceStore().groups(Platform.WHATSAPP)
    return [target for target, takes in groups if takes]


async def start(announcements):
    await announcements.write('owner', DRAFT)
    assert await announcements.send('owner', await announcements.find(ID), await audience())


async def deliver(deliveries, status=DeliveryStatus.SENT):
    delivery = await deliveries.claim(Platform.WHATSAPP, 'id')
    await deliveries.finish(delivery, status, message_id='id', error=None)
    return delivery


async def audited():
    return [entry.change.action for entry in reversed(await SqlAuditStore().latest())]


class TestAudience:
    @pytest.mark.anyio
    async def test_a_group_is_out_once_it_turns_announcements_off(self, announcements):
        await SqlConfigStore().set_override(group('1@g.us'), 'avisos', enabled=False)

        assert [target.native_id for target in await audience()] == ['2@g.us']

    @pytest.mark.anyio
    async def test_follows_what_the_group_policy_shows(self, announcements):
        for native_id in ('1@g.us', '2@g.us'):
            await SqlConfigStore().set_policy(group(native_id), ChatPolicy.CURATED)
        await SqlConfigStore().set_override(group('1@g.us'), 'avisos', enabled=True)

        assert [target.native_id for target in await audience()] == ['1@g.us']

    @pytest.mark.anyio
    async def test_a_blocked_group_or_one_the_bot_left_is_out(self, announcements):
        block = GlobalBlock(UUID(int=1), Platform.WHATSAPP, BlockKind.GROUP, '1@g.us')
        await SqlBlockStore().add('owner', block)
        await SqlChatStore().replace(Platform.WHATSAPP, {'1@g.us': 'Resenha'})

        assert await audience() == []


class TestDraft:
    @pytest.mark.anyio
    async def test_is_written_changed_and_deleted(self, announcements):
        assert await announcements.write('owner', DRAFT)
        both = Announcement(ID, 'Tchau', (Platform.WHATSAPP, Platform.DISCORD))
        assert await announcements.write('owner', both)

        [found] = await announcements.latest()
        assert (found.text, found.platforms) == (both.text, both.platforms)
        assert found.status is AnnouncementStatus.DRAFT

        assert await announcements.delete('owner', ID)
        assert not await announcements.delete('owner', ID)
        assert await announcements.find(ID) is None
        assert await audited() == [
            'announcement.create',
            'announcement.edit',
            'announcement.delete',
        ]

    @pytest.mark.anyio
    async def test_can_not_change_after_it_was_sent(self, announcements):
        await start(announcements)

        assert not await announcements.write('owner', DRAFT)
        assert not await announcements.delete('owner', ID)
        assert not await announcements.send('owner', DRAFT, [])

    @pytest.mark.anyio
    async def test_is_not_sent_when_it_changed_since_it_was_read(self, announcements):
        await announcements.write('owner', DRAFT)
        read = await announcements.find(ID)
        await announcements.write('owner', Announcement(ID, 'Outro', (Platform.WHATSAPP,)))

        assert not await announcements.send('owner', read, await audience())


class TestDelivery:
    @pytest.mark.anyio
    async def test_each_chat_gets_it_once_and_then_it_is_done(self, announcements, deliveries):
        await start(announcements)
        assert await deliveries.next_announcement(Platform.WHATSAPP) == ID
        assert await deliveries.next_announcement(Platform.TELEGRAM) is None

        chats = [(await deliver(deliveries)).chat for _ in range(2)]

        assert chats == ['1@g.us', '2@g.us']
        assert await deliveries.claim(Platform.WHATSAPP, 'id') is None
        found = await announcements.find(ID)
        assert found.status is AnnouncementStatus.DONE
        assert found.deliveries == {DeliveryStatus.SENT: 2}

    @pytest.mark.anyio
    async def test_who_turned_it_off_after_the_start_is_skipped(self, announcements, deliveries):
        await start(announcements)
        for native_id in ('1@g.us', '2@g.us'):
            await SqlConfigStore().set_override(group(native_id), 'avisos', enabled=False)

        assert await deliveries.claim(Platform.WHATSAPP, 'id') is None

        found = await announcements.find(ID)
        assert found.status is AnnouncementStatus.DONE
        assert found.deliveries == {DeliveryStatus.SKIPPED: 2}

    @pytest.mark.anyio
    async def test_what_a_crash_interrupted_is_never_sent_again(self, announcements, deliveries):
        await start(announcements)
        await deliveries.claim(Platform.WHATSAPP, 'id')

        await deliveries.recover(Platform.TELEGRAM)
        await deliveries.recover(Platform.WHATSAPP)

        assert (await deliver(deliveries)).chat == '2@g.us'
        found = await announcements.find(ID)
        assert found.status is AnnouncementStatus.DONE
        assert found.deliveries == {DeliveryStatus.UNKNOWN: 1, DeliveryStatus.SENT: 1}

    @pytest.mark.anyio
    async def test_counts_the_tries_of_the_day(self, announcements, deliveries):
        await start(announcements)
        await deliver(deliveries, DeliveryStatus.FAILED)
        now = datetime.now(UTC)

        assert await deliveries.tried_since(Platform.WHATSAPP, now - timedelta(hours=1)) == 1
        assert await deliveries.tried_since(Platform.WHATSAPP, now + timedelta(hours=1)) == 0
        assert await deliveries.tried_since(Platform.DISCORD, now - timedelta(hours=1)) == 0


class TestStop:
    @pytest.mark.anyio
    async def test_the_rest_waits_until_it_goes_on(self, announcements, deliveries):
        await start(announcements)
        await deliver(deliveries, DeliveryStatus.FAILED)
        assert not await announcements.resume('owner', ID)

        assert await announcements.stop('bot', ID, StopReason.FAILURES)

        assert await deliveries.next_announcement(Platform.WHATSAPP) is None
        assert (await announcements.find(ID)).stop_reason is StopReason.FAILURES
        assert not await announcements.stop('bot', ID, StopReason.FAILURES)

        assert await announcements.resume('owner', ID)

        # The failed one surely didn't arrive, so it is tried again with the same id.
        again = await deliveries.claim(Platform.WHATSAPP, 'another')
        assert (again.chat, again.message_id) == ('1@g.us', 'id')
        assert (await audited())[-2:] == ['announcement.stop', 'announcement.resume']

    @pytest.mark.anyio
    async def test_going_on_with_nothing_left_ends_it(self, announcements, deliveries):
        await start(announcements)
        await deliver(deliveries)
        await deliveries.claim(Platform.WHATSAPP, 'id')
        await announcements.stop('owner', ID, StopReason.PERSON)
        await deliveries.recover(Platform.WHATSAPP)

        assert await announcements.resume('owner', ID)

        assert (await announcements.find(ID)).status is AnnouncementStatus.DONE


class TestSchedule:
    @pytest.mark.anyio
    async def test_waits_for_its_moment_and_can_be_taken_back(self, announcements):
        later, sooner = datetime(2999, 1, 2, tzinfo=UTC), datetime(2999, 1, 1, tzinfo=UTC)
        other = Announcement(UUID(int=8), 'Depois', (Platform.WHATSAPP,))
        await announcements.write('owner', DRAFT)
        await announcements.write('owner', other)
        assert await announcements.scheduled() == []

        assert await announcements.schedule('owner', other.id, later)
        assert await announcements.schedule('owner', ID, sooner)

        following, *_ = await announcements.scheduled()
        assert (following.id, following.scheduled_for) == (ID, sooner)
        assert not await announcements.write('owner', DRAFT)

        assert await announcements.schedule('owner', ID, None)
        assert not await announcements.schedule('owner', ID, None)
        assert [one.id for one in await announcements.scheduled()] == [other.id]
        unscheduled, *_ = await SqlAuditStore().latest()
        assert unscheduled.change.before['at'] == sooner.isoformat()
        assert unscheduled.change.after['at'] is None
        assert (await announcements.find(ID)).status is AnnouncementStatus.DRAFT

    @pytest.mark.anyio
    async def test_starts_like_a_draft(self, announcements):
        await announcements.write('owner', DRAFT)
        await announcements.schedule('owner', ID, datetime(2999, 1, 1, tzinfo=UTC))

        assert await announcements.send('bot', (await announcements.scheduled())[0], [])

        found = await announcements.find(ID)
        assert (found.status, found.scheduled_for) == (AnnouncementStatus.SENDING, None)


class TestAttachment:
    @pytest.mark.anyio
    async def test_is_replaced_taken_off_and_kept_until_the_last_chat(
        self, announcements, deliveries
    ):
        photo = Attachment.of('foto.png', 'image/png', b'png')
        assert not await announcements.attach('owner', ID, photo)
        await announcements.write('owner', DRAFT)
        await announcements.attach('owner', ID, Attachment.of('a.pdf', 'application/pdf', b'pdf'))
        await announcements.attach('owner', ID, None)
        assert await deliveries.attachment(ID) is None
        assert await announcements.attach('owner', ID, photo)
        assert (await announcements.find(ID)).attachment == 'foto.png'

        await start(announcements)
        await deliver(deliveries)
        assert await deliveries.attachment(ID) == photo
        await deliver(deliveries)

        assert (await deliveries.attachment(ID)).data == b''
        assert (await announcements.find(ID)).attachment == 'foto.png'
        assert not await announcements.attach('owner', ID, None)


class TestRetract:
    @pytest.mark.anyio
    async def test_deletes_each_message_and_can_try_the_kept_ones_again(
        self, announcements, deliveries
    ):
        await start(announcements)
        assert not await announcements.retract('owner', ID)
        for _ in range(2):
            await deliver(deliveries)
        assert await deliveries.next_retraction(Platform.WHATSAPP) is None

        assert await announcements.retract('owner', ID)

        for status in (DeliveryStatus.RETRACTED, DeliveryStatus.KEPT):
            message = await deliveries.next_retraction(Platform.WHATSAPP)
            assert message.message_id == 'id'
            await deliveries.finish(message, status, message_id='id', error=None)
        found = await announcements.find(ID)
        assert found.status is AnnouncementStatus.RETRACTED
        assert found.deliveries == {DeliveryStatus.RETRACTED: 1, DeliveryStatus.KEPT: 1}

        assert await announcements.retract('owner', ID)

        assert (await deliveries.next_retraction(Platform.WHATSAPP)).chat == '2@g.us'

    @pytest.mark.anyio
    async def test_one_on_its_way_is_deleted_after_it_arrives(self, announcements, deliveries):
        await start(announcements)
        delivery = await deliveries.claim(Platform.WHATSAPP, 'id')
        await announcements.stop('owner', ID, StopReason.PERSON)

        await announcements.retract('owner', ID)
        assert (await announcements.find(ID)).status is AnnouncementStatus.RETRACTING
        await deliveries.finish(delivery, DeliveryStatus.SENT, message_id='id', error=None)

        assert (await deliveries.next_retraction(Platform.WHATSAPP)).id == delivery.id

    @pytest.mark.anyio
    async def test_a_schedule_cancelled_at_the_last_moment_does_not_start(self, announcements):
        await announcements.write('owner', DRAFT)
        await announcements.schedule('owner', ID, datetime(2026, 1, 1, tzinfo=UTC))
        [read] = await announcements.scheduled()

        await announcements.schedule('owner', ID, None)

        assert not await announcements.send('bot', read, await audience())

    @pytest.mark.anyio
    async def test_with_nothing_sent_it_ends_at_once(self, announcements, deliveries):
        await start(announcements)
        await announcements.stop('owner', ID, StopReason.PERSON)

        assert await announcements.retract('owner', ID)

        assert (await announcements.find(ID)).status is AnnouncementStatus.RETRACTED


NUMBER = '55@s.whatsapp.net'
LID = '777@lid'


@pytest.fixture
def subscribers():
    return SqlSubscriberStore(ContactCipher(Fernet.generate_key().decode(), 'h' * 32))


class TestSubscribers:
    @pytest.mark.anyio
    async def test_are_kept_once_and_nobody_reads_who_they_are(self, announcements, subscribers):
        await subscribers.add(Platform.WHATSAPP, LID, NUMBER)
        await subscribers.add(Platform.WHATSAPP, LID, LID)

        [person] = await subscribers.targets(Platform.WHATSAPP)
        assert await subscribers.targets(Platform.TELEGRAM) == []
        async with Database.session() as session:
            assert await subscribers.address(session, Platform.WHATSAPP, person.id) == LID
            [row] = await session.execute(text('SELECT * FROM subscriber'))
        assert not any('777' in str(value) for value in row[1:3])

    @pytest.mark.anyio
    async def test_leave_by_any_of_their_ids(self, announcements, subscribers):
        await subscribers.add(Platform.WHATSAPP, NUMBER, NUMBER)

        assert await subscribers.remove(Platform.WHATSAPP, [NUMBER, LID])

        assert not await subscribers.remove(Platform.WHATSAPP, [NUMBER, LID])
        assert await subscribers.targets(Platform.WHATSAPP) == []

    @pytest.mark.anyio
    async def test_a_blocked_one_is_out(self, announcements, subscribers):
        await subscribers.add(Platform.WHATSAPP, LID, NUMBER)
        block = GlobalBlock(UUID(int=1), Platform.WHATSAPP, BlockKind.PERSON, NUMBER, LID)

        await SqlBlockStore().add('owner', block)

        assert await subscribers.targets(Platform.WHATSAPP) == []

    @pytest.mark.anyio
    async def test_get_it_unless_they_left_meanwhile(self, announcements, subscribers):
        deliveries = SqlDeliveryStore(subscribers)
        for person in (LID, '888@lid'):
            await subscribers.add(Platform.WHATSAPP, person, person)
        await announcements.write('owner', DRAFT)
        targets = await subscribers.targets(Platform.WHATSAPP)
        await announcements.send('owner', await announcements.find(ID), targets)

        delivery = await deliver(deliveries)
        await subscribers.remove(Platform.WHATSAPP, [LID, '888@lid'])

        assert delivery.is_person
        assert delivery.chat in {LID, '888@lid'}
        assert await deliveries.claim(Platform.WHATSAPP, 'id') is None
        found = await announcements.find(ID)
        assert found.deliveries == {DeliveryStatus.SENT: 1, DeliveryStatus.SKIPPED: 1}

        # Their contact is gone, so there is nowhere to delete it from.
        assert await announcements.retract('owner', ID)
        assert await deliveries.next_retraction(Platform.WHATSAPP) is None
        found = await announcements.find(ID)
        assert found.status is AnnouncementStatus.RETRACTED
        assert found.deliveries == {DeliveryStatus.KEPT: 1, DeliveryStatus.SKIPPED: 1}

    @pytest.mark.anyio
    async def test_the_message_is_deleted_for_who_is_still_here(self, announcements, subscribers):
        deliveries = SqlDeliveryStore(subscribers)
        await subscribers.add(Platform.WHATSAPP, LID, LID)
        await announcements.write('owner', DRAFT)
        targets = await subscribers.targets(Platform.WHATSAPP)
        await announcements.send('owner', await announcements.find(ID), targets)
        await deliver(deliveries)

        await announcements.retract('owner', ID)

        assert (await deliveries.next_retraction(Platform.WHATSAPP)).chat == LID
