from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import Select, delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from bot.domain.models.chats.announcement import Target
from bot.domain.models.command.config import Platform
from bot.domain.models.people.global_block import BlockKind
from bot.infrastructure.announcements.announcement_tables import SubscriberRow
from bot.infrastructure.announcements.contact_cipher import ContactCipher
from bot.infrastructure.database.database import database_session
from bot.infrastructure.database.switch_tables import GlobalBlockRow


class SqlSubscriberStore:
    """Who asked for the announcements in private. Nobody else is stored."""

    def __init__(self, cipher: ContactCipher) -> None:
        self._cipher = cipher

    async def add(self, platform: Platform, person: str, address: str) -> None:
        """Keep where to write to this person. Asking twice changes nothing."""
        new = insert(SubscriberRow).values(
            platform=platform,
            contact_hash=self._cipher.fingerprint(person),
            contact_encrypted=self._cipher.encrypt(address),
        )
        async with database_session() as session:
            await session.execute(
                new.on_conflict_do_update(
                    constraint='uq_subscriber_platform_contact',
                    set_={'contact_encrypted': new.excluded.contact_encrypted},
                )
            )
            await session.commit()

    async def remove(self, platform: Platform, person: Iterable[str]) -> bool:
        """Forget them, by any of their ids. False if they weren't here."""
        gone = delete(SubscriberRow).where(
            SubscriberRow.platform == platform,
            SubscriberRow.contact_hash.in_([self._cipher.fingerprint(one) for one in person]),
        )
        async with database_session() as session:
            removed = await session.scalars(gone.returning(SubscriberRow.id))
            found = bool(removed.all())
            await session.commit()
            return found


class SqlSubscriberContacts:
    """How to reach who asked for the announcements."""

    def __init__(self, cipher: ContactCipher) -> None:
        self._cipher = cipher

    async def targets(self, platform: Platform) -> list[Target]:
        async with database_session() as session:
            query = await self._heard(session, platform)
            rows = await session.scalars(query.order_by(SubscriberRow.id))
            return [Target(row.id, platform, '') for row in rows]

    async def address(self, session: AsyncSession, platform: Platform, id_: UUID) -> str | None:
        """Where to write to them. None once they left, or the bot ignores them."""
        query = await self._heard(session, platform)
        row = await session.scalar(query.where(SubscriberRow.id == id_))
        return self._cipher.decrypt(row.contact_encrypted) if row else None

    async def _heard(
        self, session: AsyncSession, platform: Platform
    ) -> Select[tuple[SubscriberRow]]:
        """Without the blocked ones: the bot wouldn't hear their ,avisos off."""
        blocks = await session.execute(
            select(GlobalBlockRow.native_id, GlobalBlockRow.alt_id).where(
                GlobalBlockRow.platform == platform, GlobalBlockRow.kind == BlockKind.PERSON
            )
        )
        ignored = [self._cipher.fingerprint(one) for ids in blocks for one in ids if one]
        return select(SubscriberRow).where(
            SubscriberRow.platform == platform, SubscriberRow.contact_hash.not_in(ignored)
        )
