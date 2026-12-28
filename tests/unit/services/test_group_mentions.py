from typing import NamedTuple

import pytest

from bot.domain.models.chats.mention_list import MentionList
from bot.domain.models.chats.removal_targets import RemovalTargets
from bot.domain.services.group.mention_list_members import MentionListMembers
from bot.domain.services.group.mention_list_owner import MentionListOwner
from bot.domain.services.group.mention_list_reader import MentionListReader

CHAT = '120363044041082732@g.us'
ANA = '5511999990000@s.whatsapp.net'
BIA = '5511999990001@s.whatsapp.net'


class _Lists:
    def __init__(self, *lists: MentionList) -> None:
        self._lists = {one.name: one for one in lists}

    async def of_chat(self, chat_jid: str) -> list[MentionList]:
        return list(self._lists.values())

    async def create(self, chat_jid: str, new: MentionList) -> bool:
        return self._lists.setdefault(new.name, new) is new

    async def delete(self, chat_jid: str, name: str) -> bool:
        return self._lists.pop(name, None) is not None

    async def rename(self, chat_jid: str, old_name: str, new_name: str) -> bool:
        if old_name not in self._lists or new_name in self._lists:
            return False
        self._lists[new_name] = MentionList(new_name, self._lists.pop(old_name).members)
        return True

    async def add(self, chat_jid: str, name: str, jids: list[str]) -> bool:
        if name not in self._lists:
            return False
        members = self._lists[name].members
        members.extend(jid for jid in jids if jid not in members)
        return True

    async def remove(self, chat_jid: str, name: str, jids: list[str]) -> bool:
        raise ConnectionError


class _Mentions(NamedTuple):
    reader: MentionListReader
    owner: MentionListOwner
    members: MentionListMembers


@pytest.fixture
def mentions():
    lists = _Lists(MentionList('lol', [ANA]), MentionList('devs', [BIA]))
    return _Mentions(
        MentionListReader(lists), MentionListOwner(lists, lists), MentionListMembers(lists, lists)
    )


@pytest.fixture
def no_mentions():
    lists = _Lists()
    return _Mentions(
        MentionListReader(lists), MentionListOwner(lists, lists), MentionListMembers(lists, lists)
    )


class TestCreate:
    @pytest.mark.anyio
    async def test_the_sender_joins_once_with_the_mentioned(self, mentions):
        result = await mentions.owner.create(
            CHAT, '5511999990000:3@s.whatsapp.net', 'cs', [ANA, BIA]
        )

        assert result == {'ok': True, 'group_name': 'cs'}
        assert (await mentions.reader.list_one(CHAT, 'cs'))['participants'] == [ANA, BIA]

    @pytest.mark.anyio
    async def test_a_taken_name_is_refused(self, mentions):
        result = await mentions.owner.create(CHAT, ANA, 'lol', [])

        assert result == {'ok': False, 'message': 'Já existe um grupo com o nome *lol* 😔'}


class TestRename:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('old_name', 'new_name', 'expected'),
        [
            ('lol', 'league', {'ok': True, 'old_name': 'lol', 'new_name': 'league'}),
            (
                'lol',
                'devs',
                {'ok': False, 'message': 'Já existe um grupo com o nome *devs* 😔'},
            ),
            (
                'cs',
                'valorant',
                {'ok': False, 'message': 'Não existe um grupo com o nome *cs* 😔'},
            ),
        ],
        ids=['renamed', 'taken', 'missing'],
    )
    async def test_says_what_happened(self, mentions, old_name, new_name, expected):
        assert await mentions.owner.rename(CHAT, old_name, new_name) == expected


class TestDelete:
    @pytest.mark.anyio
    async def test_the_second_delete_finds_nothing(self, mentions):
        first = await mentions.owner.delete(CHAT, 'lol')
        second = await mentions.owner.delete(CHAT, 'lol')

        assert (first['ok'], second['ok']) == (True, False)


class TestList:
    @pytest.mark.anyio
    async def test_lists_every_group_of_the_chat(self, mentions):
        result = await mentions.reader.list_all(CHAT)

        assert [group['name'] for group in result['groups']] == ['lol', 'devs']

    @pytest.mark.anyio
    async def test_a_chat_without_groups(self, no_mentions):
        expected = {'ok': False, 'message': 'Você não tem grupos 😔'}

        assert await no_mentions.reader.list_all(CHAT) == expected
        assert await no_mentions.reader.mention(CHAT, 'lol') == expected

    @pytest.mark.anyio
    async def test_a_missing_group(self, mentions):
        result = await mentions.reader.mention(CHAT, 'cs')

        assert result == {'ok': False, 'message': 'Não existe um grupo com o nome *cs* 😔'}


class TestAdd:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('mentioned', 'members', 'self_only'),
        [([], [BIA, ANA], True), ([ANA], [BIA, ANA], False), ([BIA], [BIA], False)],
    )
    async def test_adds_the_mentioned_or_the_sender(self, mentions, mentioned, members, self_only):
        result = await mentions.members.add(CHAT, 'devs', ANA, mentioned)

        assert result == {'ok': True, 'group_name': 'devs', 'self_only': self_only}
        assert (await mentions.reader.list_one(CHAT, 'devs'))['participants'] == members


class TestExit:
    @pytest.mark.anyio
    async def test_a_dead_database_is_a_polite_answer(self, mentions):
        result = await mentions.members.exit(CHAT, 'lol', ANA, RemovalTargets())

        assert result == {'ok': False, 'message': 'Não consegui remover os participantes 😔'}
