from dataclasses import dataclass
from typing import Self

from bot.domain.models.command.command_data import CommandData
from bot.domain.shared.dev_key import DevKey
from bot.domain.shared.jid import normalize_jid, participant_jids


@dataclass(frozen=True)
class BlockedMember:
    # A LID and a phone number can't be mapped to each other, so a member keeps both.
    key: str
    alt_key: str | None = None

    @property
    def keys(self) -> frozenset[str]:
        return frozenset(key for key in (self.key, self.alt_key) if key)

    @classmethod
    def of_participant(cls, entry: dict) -> Self:
        key, *others = participant_jids(entry)
        return cls(key=key, alt_key=others[0] if others else None)

    @classmethod
    def of_sender(cls, data: CommandData) -> Self:
        # A group with LIDs sends the phone number as sender_jid and the LID as participant.
        alt_key = normalize_jid(data.participant) if data.participant else None
        return cls(key=normalize_jid(DevKey.of(data)), alt_key=alt_key)
