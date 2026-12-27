from collections.abc import Awaitable
from typing import Any, ClassVar

import structlog

from bot.domain.models.chats.mention_list import MentionList
from bot.domain.models.chats.removal_targets import RemovalTargets
from bot.domain.shared.jid import normalize_jids
from bot.ports.storage.mention_lists_port import MentionListEditsPort, MentionListsPort

logger = structlog.get_logger()

type Outcome = dict[str, Any]


class RefusedError(Exception):
    """Raised with the reply for something the chat's lists don't allow."""


class GroupMentionsService:
    """What `,grupo` does to a chat's mention lists, as the reply's data or the refusal's text."""

    _NO_LISTS: ClassVar[str] = 'Você não tem grupos 😔'
    _MISSING: ClassVar[str] = 'Não existe um grupo com o nome *{}* 😔'
    _TAKEN: ClassVar[str] = 'Já existe um grupo com o nome *{}* 😔'

    def __init__(self, lists: MentionListsPort, edits: MentionListEditsPort) -> None:
        self._lists = lists
        self._edits = edits

    async def create(
        self, chat_jid: str, sender_jid: str, group_name: str, mentioned: list[str]
    ) -> Outcome:
        members = list(dict.fromkeys(normalize_jids([sender_jid, *mentioned])))
        created = self._lists.create(chat_jid, MentionList(group_name, members))
        return await self._outcome(
            self._require(created, self._TAKEN.format(group_name), {'group_name': group_name}),
            f'Não consegui criar o grupo *{group_name}* 😔',
        )

    async def rename(self, chat_jid: str, old_name: str, new_name: str) -> Outcome:
        return await self._outcome(
            self._rename(chat_jid, old_name, new_name),
            f'Não consegui renomear o grupo *{old_name}* 😔',
        )

    async def delete(self, chat_jid: str, group_name: str) -> Outcome:
        deleted = self._lists.delete(chat_jid, group_name)
        return await self._outcome(
            self._require(deleted, self._MISSING.format(group_name), {'group_name': group_name}),
            f'Não consegui deletar o grupo *{group_name}* 😔',
        )

    async def list_all(self, chat_jid: str) -> Outcome:
        return await self._outcome(self._all(chat_jid), 'Não consegui listar os grupos 😔')

    async def list_one(self, chat_jid: str, group_name: str) -> Outcome:
        found = self._members(chat_jid, group_name)
        return await self._outcome(found, 'Não consegui listar os grupos 😔')

    async def mention(self, chat_jid: str, group_name: str) -> Outcome:
        found = self._members(chat_jid, group_name)
        return await self._outcome(found, 'Não consegui marcar os participantes 😔')

    async def add(
        self, chat_jid: str, group_name: str, sender_jid: str, participants: list[str]
    ) -> Outcome:
        jids = normalize_jids(participants or [sender_jid])
        added = self._edits.add(chat_jid, group_name, jids)
        answer = {'group_name': group_name, 'self_only': not participants}
        return await self._outcome(
            self._require(added, self._MISSING.format(group_name), answer),
            'Não consegui adicionar os participantes 😔',
        )

    async def exit(
        self, chat_jid: str, group_name: str, sender_jid: str, targets: RemovalTargets
    ) -> Outcome:
        return await self._outcome(
            self._exit(chat_jid, group_name, sender_jid, targets),
            'Não consegui remover os participantes 😔',
        )

    @staticmethod
    async def _outcome(answer: Awaitable[Outcome], failed: str) -> Outcome:
        try:
            return {'ok': True, **await answer}
        except RefusedError as refusal:
            return {'ok': False, 'message': str(refusal)}
        except Exception:
            logger.exception('group_mentions_error', reply=failed)
            return {'ok': False, 'message': failed}

    @staticmethod
    async def _require(done: Awaitable[bool], refusal: str, answer: Outcome) -> Outcome:
        if not await done:
            raise RefusedError(refusal)
        return answer

    async def _all(self, chat_jid: str) -> Outcome:
        lists = await self._lists.of_chat(chat_jid)
        if not lists:
            raise RefusedError(self._NO_LISTS)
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
        raise RefusedError(self._MISSING.format(name))

    async def _rename(self, chat_jid: str, old_name: str, new_name: str) -> Outcome:
        if await self._edits.rename(chat_jid, old_name, new_name):
            return {'old_name': old_name, 'new_name': new_name}
        # The write already decided; this read only picks the message.
        names = [one.name for one in await self._lists.of_chat(chat_jid)]
        refusal = self._TAKEN.format(new_name) if old_name in names else None
        raise RefusedError(refusal or self._MISSING.format(old_name))

    async def _exit(
        self, chat_jid: str, name: str, sender_jid: str, targets: RemovalTargets
    ) -> Outcome:
        lists = {one.name: one.members for one in await self._lists.of_chat(chat_jid)}
        if name not in lists:
            raise RefusedError(self._MISSING.format(name))
        leaving = targets.is_self_exit
        wanted = RemovalTargets(mentioned=[sender_jid]) if leaving else targets
        members = wanted.resolve(lists[name])
        # The list above can be stale by now, so only the write says who was removed.
        if not members or not await self._edits.remove(chat_jid, name, members):
            refusal = f'Você não está no grupo *{name}* 😔' if leaving else None
            raise RefusedError(refusal or 'Nenhum participante encontrado para remover 😔')
        return {'group_name': name, 'self_only': leaving}
