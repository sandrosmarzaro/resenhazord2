from bot.domain.models.chats.mention_list import MentionList
from bot.ports.storage.mention_lists_port import MentionListsPort, MentionNicknamesPort


class MentionNicknames:
    """The other names a chat gives to its mention lists: *,grupo league* calls *lol*."""

    def __init__(self, lists: MentionListsPort, nicknames: MentionNicknamesPort) -> None:
        self._lists = lists
        self._nicknames = nicknames

    async def name_of(self, chat_jid: str, typed: str) -> str:
        """The list's own name, or what was typed when it is nobody's nickname."""
        owner = await self._owner(chat_jid, typed)
        return owner.name if owner else typed

    async def give(self, chat_jid: str, typed: str, nickname: str) -> str:
        """Gives the nickname and tells how it went."""
        name = await self.name_of(chat_jid, typed)
        if await self._nicknames.add(chat_jid, name, nickname):
            return f'Agora *,grupo {nickname}* também chama o grupo *{name}*! 🎉'
        # The write already decided; this read only picks the message.
        if any(one.name == name for one in await self._lists.of_chat(chat_jid)):
            return f'Já existe um grupo ou apelido com o nome *{nickname}* 😔'
        return f'Não existe um grupo com o nome *{typed}* 😔'

    async def drop(self, chat_jid: str, nickname: str) -> str | None:
        """The name of the list that lost the nickname, or None when it is nobody's."""
        owner = await self._owner(chat_jid, nickname)
        if owner is None or not await self._nicknames.remove(chat_jid, owner.name, nickname):
            return None
        return owner.name

    async def _owner(self, chat_jid: str, nickname: str) -> MentionList | None:
        lists = await self._lists.of_chat(chat_jid)
        return next((one for one in lists if nickname in one.nicknames), None)
