from collections.abc import Iterable
from typing import ClassVar

from bot.domain.shared.jid import normalize_jid, participant_jids, strip_jid


class BirthdayGaps:
    """Who in the group has no birthday yet, written so that nobody is mentioned."""

    MAX_NUMBERS: ClassVar[int] = 30
    _PHONE_SUFFIX: ClassVar[str] = '@s.whatsapp.net'

    def __init__(self, participants: list[dict], known: Iterable[str]) -> None:
        known = set(known)
        missing = [entry for entry in participants if known.isdisjoint(participant_jids(entry))]
        # Only the group's own id: a LID means that WhatsApp hides the phone from the members.
        self._missing = [normalize_jid(entry['id']) for entry in missing]

    def __str__(self) -> str:
        if not self._missing:
            return '🎉 Todo mundo do grupo já tem data!'
        phones = [jid for jid in self._missing if jid.endswith(self._PHONE_SUFFIX)]
        shown = phones[: self.MAX_NUMBERS]
        lines = [f'- +{strip_jid(phone)}' for phone in shown]
        if left := len(self._missing) - len(shown):
            lines.append(
                f'- e mais {left}' if shown else f'{left} do grupo, com o número escondido'
            )
        return '🤷 *SEM DATA* 🤷\n\n' + '\n'.join(lines)
