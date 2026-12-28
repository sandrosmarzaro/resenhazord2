from bot.domain.models.chats.mention_list import MentionList
from bot.domain.services.group.mention_outcome import (
    MISSING,
    TAKEN,
    Outcome,
    RefusedError,
    outcome,
    require,
)
from bot.domain.shared.jid import normalize_jids
from bot.ports.storage.mention_lists_port import MentionListEditsPort, MentionListsPort


class MentionListOwner:
    """Which lists a chat has."""

    def __init__(self, lists: MentionListsPort, edits: MentionListEditsPort) -> None:
        self._lists = lists
        self._edits = edits

    async def create(
        self, chat_jid: str, sender_jid: str, group_name: str, mentioned: list[str]
    ) -> Outcome:
        members = list(dict.fromkeys(normalize_jids([sender_jid, *mentioned])))
        created = self._lists.create(chat_jid, MentionList(group_name, members))
        return await outcome(
            require(created, TAKEN.format(group_name), {'group_name': group_name}),
            f'Não consegui criar o grupo *{group_name}* 😔',
        )

    async def rename(self, chat_jid: str, old_name: str, new_name: str) -> Outcome:
        return await outcome(
            self._rename(chat_jid, old_name, new_name),
            f'Não consegui renomear o grupo *{old_name}* 😔',
        )

    async def delete(self, chat_jid: str, group_name: str) -> Outcome:
        deleted = self._lists.delete(chat_jid, group_name)
        return await outcome(
            require(deleted, MISSING.format(group_name), {'group_name': group_name}),
            f'Não consegui deletar o grupo *{group_name}* 😔',
        )

    async def _rename(self, chat_jid: str, old_name: str, new_name: str) -> Outcome:
        if await self._edits.rename(chat_jid, old_name, new_name):
            return {'old_name': old_name, 'new_name': new_name}
        # The write already decided; this read only picks the message.
        names = [one.name for one in await self._lists.of_chat(chat_jid)]
        refusal = TAKEN.format(new_name) if old_name in names else None
        raise RefusedError(refusal or MISSING.format(old_name))
