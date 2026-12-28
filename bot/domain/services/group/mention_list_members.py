from bot.domain.models.chats.removal_targets import RemovalTargets
from bot.domain.services.group.mention_outcome import (
    MISSING,
    Outcome,
    RefusedError,
    outcome,
    require,
)
from bot.domain.shared.jid import normalize_jids
from bot.ports.storage.mention_lists_port import MentionListEditsPort, MentionListsPort


class MentionListMembers:
    """Who is in a list."""

    def __init__(self, lists: MentionListsPort, edits: MentionListEditsPort) -> None:
        self._lists = lists
        self._edits = edits

    async def add(
        self, chat_jid: str, group_name: str, sender_jid: str, participants: list[str]
    ) -> Outcome:
        jids = normalize_jids(participants or [sender_jid])
        added = self._edits.add(chat_jid, group_name, jids)
        answer = {'group_name': group_name, 'self_only': not participants}
        return await outcome(
            require(added, MISSING.format(group_name), answer),
            'Não consegui adicionar os participantes 😔',
        )

    async def exit(
        self, chat_jid: str, group_name: str, sender_jid: str, targets: RemovalTargets
    ) -> Outcome:
        return await outcome(
            self._exit(chat_jid, group_name, sender_jid, targets),
            'Não consegui remover os participantes 😔',
        )

    async def _exit(
        self, chat_jid: str, name: str, sender_jid: str, targets: RemovalTargets
    ) -> Outcome:
        lists = {one.name: one.members for one in await self._lists.of_chat(chat_jid)}
        if name not in lists:
            raise RefusedError(MISSING.format(name))
        leaving = targets.is_self_exit
        wanted = RemovalTargets(mentioned=[sender_jid]) if leaving else targets
        members = wanted.resolve(lists[name])
        # The list above can be stale by now, so only the write says who was removed.
        if not members or not await self._edits.remove(chat_jid, name, members):
            refusal = f'Você não está no grupo *{name}* 😔' if leaving else None
            raise RefusedError(refusal or 'Nenhum participante encontrado para remover 😔')
        return {'group_name': name, 'self_only': leaving}
