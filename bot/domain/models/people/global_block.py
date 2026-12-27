from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from bot.domain.models.command.command_data import CommandData
from bot.domain.models.command.config import Platform
from bot.domain.models.people.blocked_member import BlockedMember


class BlockKind(StrEnum):
    PERSON = 'person'
    GROUP = 'group'


@dataclass(frozen=True)
class GlobalBlock:
    """A person or a group the bot ignores everywhere."""

    id: UUID
    platform: Platform
    kind: BlockKind
    native_id: str
    # A person on WhatsApp has a phone number and a LID, and a message may bring either.
    alt_id: str | None = None

    def covers(self, data: CommandData) -> bool:
        if self.platform != (data.platform or Platform.WHATSAPP):
            return False
        if self.kind is BlockKind.GROUP:
            return data.is_group and data.jid == self.native_id
        return not BlockedMember.of_sender(data).keys.isdisjoint({self.native_id, self.alt_id})
