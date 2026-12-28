import asyncio
from datetime import UTC, date, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from bot.domain.models.agent.curation_item import CurationItem, CurationSource
from bot.domain.models.agent.retrieved_example import RetrievedExample
from bot.infrastructure.agent.curation_store import SqlCurationInbox, SqlCurationVerdicts
from bot.infrastructure.database.database import Database
from bot.infrastructure.database.models import Base

MONDAY = date(2026, 12, 21)
TUESDAY = date(2026, 12, 22)
ONE = UUID(int=1)
TWO = UUID(int=2)


def item(item_id: UUID = ONE, source=CurationSource.LOW_CONFIDENCE, day=MONDAY) -> CurationItem:
    return CurationItem(item_id, source, 'toca rock', ',música rock', 0.5, day)


async def publish(pending: CurationItem) -> str:
    return pending.command


async def correct(_pending: CurationItem) -> str:
    return ',oi'


VERDICTS = SqlCurationVerdicts()


@pytest.fixture
async def inbox(postgres_url):
    Database.reset()
    Database.configure(postgres_url)
    async with Database.engine().begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.execute(text('TRUNCATE curation_item, agent_example'))
    yield SqlCurationInbox()
    await Database.close()


class TestAdd:
    @pytest.mark.anyio
    async def test_a_redelivered_proposal_is_kept_once(self, inbox):
        await inbox.add(item())
        await inbox.add(item())

        assert await inbox.pending() == [item()]

    @pytest.mark.anyio
    @pytest.mark.parametrize('denial_first', [True, False])
    async def test_a_denial_marks_the_proposal_it_answers(self, inbox, denial_first):
        denied = item(source=CurationSource.DENIED)
        for each in (denied, item()) if denial_first else (item(), denied):
            await inbox.add(each)

        assert await inbox.pending() == [denied]

    @pytest.mark.anyio
    async def test_keeps_no_time_of_day(self, inbox):
        await inbox.add(item())

        async with Database.session() as session:
            query = text('SELECT created_at, updated_at FROM curation_item')
            [times] = await session.execute(query)

        # Midnight in Brazil.
        assert set(times) == {datetime(2026, 12, 21, 3, tzinfo=UTC)}


class TestPending:
    @pytest.mark.anyio
    async def test_lists_the_newest_days_first(self, inbox):
        await inbox.add(item(ONE, day=MONDAY))
        await inbox.add(item(TWO, day=TUESDAY))

        assert [pending.id for pending in await inbox.pending()] == [TWO, ONE]


class TestApprove:
    @pytest.mark.anyio
    async def test_the_item_becomes_an_example(self, inbox):
        await inbox.add(item())

        assert await VERDICTS.approve(ONE, publish)

        assert await inbox.pending() == []
        assert await VERDICTS.examples() == [RetrievedExample('toca rock', ',música rock')]

    @pytest.mark.anyio
    async def test_stays_pending_when_publishing_fails(self, inbox):
        async def fail(_pending: CurationItem) -> str:
            raise ConnectionError

        await inbox.add(item())

        with pytest.raises(ConnectionError):
            await VERDICTS.approve(ONE, fail)

        assert await inbox.pending() == [item()]
        assert await VERDICTS.examples() == []

    @pytest.mark.anyio
    async def test_two_approvals_at_once_publish_one(self, inbox):
        await inbox.add(item())
        published = []

        async def record(pending: CurationItem) -> str:
            published.append(pending.id)
            return pending.command

        approved = await asyncio.gather(
            VERDICTS.approve(ONE, record), VERDICTS.approve(ONE, record)
        )

        assert sorted(approved) == [False, True]
        assert published == [ONE]

    @pytest.mark.anyio
    async def test_an_item_that_came_back_replaces_its_example(self, inbox):
        await inbox.add(item())
        await VERDICTS.approve(ONE, publish)
        await inbox.add(item(source=CurationSource.DENIED))

        assert await VERDICTS.approve(ONE, correct)

        assert [example.command for example in await VERDICTS.examples()] == [',oi']


class TestExamples:
    @pytest.mark.anyio
    async def test_lists_the_latest_approval_first(self, inbox):
        for item_id, publisher in ((ONE, publish), (TWO, correct)):
            await inbox.add(item(item_id))
            await VERDICTS.approve(item_id, publisher)

        assert [example.command for example in await VERDICTS.examples()] == [
            ',oi',
            ',música rock',
        ]


class TestReject:
    @pytest.mark.anyio
    async def test_drops_only_that_item(self, inbox):
        await inbox.add(item(ONE))
        await inbox.add(item(TWO))

        assert await VERDICTS.reject(ONE)

        assert [pending.id for pending in await inbox.pending()] == [TWO]

    @pytest.mark.anyio
    async def test_says_when_there_is_none(self, inbox):
        assert not await VERDICTS.reject(uuid4())


class TestExpire:
    @pytest.mark.anyio
    async def test_drops_the_days_before(self, inbox):
        await inbox.add(item(ONE, day=MONDAY))
        await inbox.add(item(TWO, day=TUESDAY))

        await inbox.expire(TUESDAY)

        assert [pending.id for pending in await inbox.pending()] == [TWO]
