from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import text

from bot.domain.commands.base import Platform
from bot.domain.models.announcement import (
    Announcement,
    AnnouncementStatus,
    DeliveryStatus,
    StopReason,
)
from bot.domain.models.chat_config import ChatKey, ChatPolicy, ChatType
from bot.domain.models.global_block import BlockKind, GlobalBlock
from bot.infrastructure.announcement_store import SqlAnnouncementStore
from bot.infrastructure.audience_store import SqlAudienceStore
from bot.infrastructure.audit_store import SqlAuditStore
from bot.infrastructure.block_store import SqlBlockStore
from bot.infrastructure.chat_store import SqlChatStore
from bot.infrastructure.config_store import SqlConfigStore
from bot.infrastructure.database import Database
from bot.infrastructure.delivery_store import SqlDeliveryStore
from bot.infrastructure.models import Base

ID = UUID(int=7)
DRAFT = Announcement(ID, 'Oi', (Platform.WHATSAPP,))
TABLES = 'chat, announcement, global_block, audit_entry'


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
