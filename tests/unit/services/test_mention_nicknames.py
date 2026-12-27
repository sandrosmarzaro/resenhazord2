import pytest

from bot.domain.models.chats.mention_list import MentionList
from bot.domain.services.group.mention_nicknames import MentionNicknames
from bot.ports.storage.mention_lists_port import MentionListsPort, MentionNicknamesPort

CHAT = '120363044041082732@g.us'


@pytest.fixture
def store(mocker):
    return mocker.AsyncMock(spec=MentionNicknamesPort)


@pytest.fixture
def nicknames(mocker, store):
    lists = mocker.AsyncMock(spec=MentionListsPort)
    lists.of_chat.return_value = [MentionList('lol', [], ['league']), MentionList('cs', [])]
    return MentionNicknames(lists, store)


class TestNameOf:
    @pytest.mark.anyio
    @pytest.mark.parametrize(('typed', 'name'), [('league', 'lol'), ('cs', 'cs'), ('x', 'x')])
    async def test_a_nickname_becomes_the_name_of_its_list(self, nicknames, typed, name):
        assert await nicknames.name_of(CHAT, typed) == name


class TestGive:
    @pytest.mark.anyio
    async def test_a_nickname_may_name_the_list(self, nicknames, store):
        store.add.return_value = True

        text = await nicknames.give(CHAT, 'league', 'lolzin')

        store.add.assert_awaited_once_with(CHAT, 'lol', 'lolzin')
        assert text == 'Agora *,grupo lolzin* também chama o grupo *lol*! 🎉'

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('typed', 'refusal'),
        [
            ('lol', 'Já existe um grupo ou apelido com o nome *cs* 😔'),
            ('dota', 'Não existe um grupo com o nome *dota* 😔'),
        ],
    )
    async def test_says_why_it_refused(self, nicknames, store, typed, refusal):
        store.add.return_value = False

        assert await nicknames.give(CHAT, typed, 'cs') == refusal


class TestDrop:
    @pytest.mark.anyio
    async def test_tells_which_list_lost_it(self, nicknames, store):
        store.remove.return_value = True

        assert await nicknames.drop(CHAT, 'league') == 'lol'
        store.remove.assert_awaited_once_with(CHAT, 'lol', 'league')

    @pytest.mark.anyio
    async def test_the_name_of_a_list_is_no_nickname(self, nicknames, store):
        assert await nicknames.drop(CHAT, 'lol') is None
        store.remove.assert_not_awaited()
