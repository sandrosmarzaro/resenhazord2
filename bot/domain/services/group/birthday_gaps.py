from collections.abc import Iterable
from typing import ClassVar

from bot.domain.shared.jid import participant_jids, strip_jid


class BirthdayGaps:
    """Who in the group has no birthday yet, written so that nobody is mentioned."""

    MAX_NUMBERS: ClassVar[int] = 30
    _PHONE_SUFFIX: ClassVar[str] = '@s.whatsapp.net'

    def __init__(self, participants: list[dict], known: Iterable[str]) -> None:
        known = set(known)
        people = [participant_jids(entry) for entry in participants]
        self._missing = [forms for forms in people if known.isdisjoint(forms)]

    def __str__(self) -> str:
        if not self._missing:
            return '🎉 Todo mundo do grupo já tem data!'
        phones = [forms[0] for forms in self._missing if forms[0].endswith(self._PHONE_SUFFIX)]
        shown = phones[: self.MAX_NUMBERS]
        lines = [f'- +{strip_jid(phone)}' for phone in shown]
        # A LID hides the phone number, and alone it tells the reader nothing.
        if left := len(self._missing) - len(shown):
            lines.append(f'- e mais {left}' if shown else f'- {left} sem número visível')
        return '🤷 *SEM DATA* 🤷\n\n' + '\n'.join(lines)
