from typing import ClassVar

from bot.domain.services.group.mention_outcome import MISSING, Outcome, RefusedError, outcome
from bot.ports.storage.mention_lists_port import MentionListsPort


class MentionListReader:
    NO_LISTS: ClassVar[str] = 'Você não tem grupos 😔'

    def __init__(self, lists: MentionListsPort) -> None:
        self._lists = lists

    async def list_all(self, chat_jid: str) -> Outcome:
        return await outcome(self._all(chat_jid), 'Não consegui listar os grupos 😔')

    async def list_one(self, chat_jid: str, group_name: str) -> Outcome:
        found = self._members(chat_jid, group_name)
        return await outcome(found, 'Não consegui listar os grupos 😔')

    async def mention(self, chat_jid: str, group_name: str) -> Outcome:
        found = self._members(chat_jid, group_name)
        return await outcome(found, 'Não consegui marcar os participantes 😔')

    async def _all(self, chat_jid: str) -> Outcome:
        lists = await self._lists.of_chat(chat_jid)
        if not lists:
            raise RefusedError(self.NO_LISTS)
        return {
            'groups': [
                {'name': one.name, 'participants': one.members, 'nicknames': one.nicknames}
                for one in lists
            ]
        }

    async def _members(self, chat_jid: str, name: str) -> Outcome:
        for one in (await self._all(chat_jid))['groups']:
            if one['name'] == name:
                return one
        raise RefusedError(MISSING.format(name))
