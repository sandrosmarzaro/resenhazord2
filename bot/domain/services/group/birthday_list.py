from typing import ClassVar

from bot.domain.models.chats.birthday import Birthday
from bot.domain.shared.jid import normalize_jid, participant_jids, strip_jid


class BirthdayList:
    """A group's birthdays and who has none, by name, so that nobody is called for nothing."""

    MAX_MISSING: ClassVar[int] = 30
    _PHONE_SUFFIX: ClassVar[str] = '@s.whatsapp.net'

    def __init__(self, birthdays: list[Birthday], participants: list[dict], bot_jid: str) -> None:
        self._birthdays = birthdays
        self._names = {
            jid: name
            for entry in participants
            if (name := entry.get('notify'))
            for jid in participant_jids(entry)
        }
        known = {bot_jid, *(normalize_jid(birthday.user_jid) for birthday in birthdays)}
        self._has_members = bool(participants)
        self._missing = [
            normalize_jid(entry['id'])
            for entry in participants
            if known.isdisjoint(participant_jids(entry))
        ]

    @property
    def mentions(self) -> list[str]:
        """Who has a date and no known name. WhatsApp only shows it in a mention."""
        return [one.user_jid for one in self._birthdays if self._name(one.user_jid) is None]

    def __str__(self) -> str:
        dates = '\n'.join(f'- {one.when} {self._called(one.user_jid)}' for one in self._birthdays)
        text = f'🎂 *ANIVERSÁRIOS* 🎂\n\n{dates}'
        # Without WhatsApp the dates go alone, since they come from the database.
        return f'{text}\n\n{self._gaps()}' if self._has_members else text

    def _called(self, jid: str) -> str:
        return self._name(jid) or f'@{strip_jid(jid)}'

    def _name(self, jid: str) -> str | None:
        return self._names.get(normalize_jid(jid))

    def _gaps(self) -> str:
        if not self._missing:
            return '🎉 Todo mundo do grupo já tem data!'
        names = sorted(filter(None, map(self._name, self._missing)), key=str.casefold)
        # Only the group's own id: a LID means that WhatsApp hides the phone from the members.
        phones = [
            f'+{strip_jid(jid)}'
            for jid in self._missing
            if self._name(jid) is None and jid.endswith(self._PHONE_SUFFIX)
        ]
        lines = [f'- {called}' for called in [*names, *phones][: self.MAX_MISSING]]
        if left := len(self._missing) - len(lines):
            lines.append(
                f'- e mais {left}' if lines else f'{left} do grupo, com o número escondido'
            )
        return '🤷 *SEM DATA* 🤷\n\n' + '\n'.join(lines)
