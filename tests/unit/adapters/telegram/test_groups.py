import pytest
from telegram import ChatMemberLeft, ChatMemberMember, User
from telegram.error import BadRequest, ChatMigrated, Forbidden, NetworkError

from bot.adapters.telegram.groups import group_name, groups, leave

BOT = User(id=42, first_name='Resenhazord', is_bot=True)


@pytest.fixture
def bot(mocker):
    async def get_chat_member(chat, person):
        assert person == BOT.id
        answers = {
            -1: ChatMemberMember(user=BOT),
            -2: ChatMemberLeft(user=BOT),
            -3: Forbidden('kicked'),
            -4: BadRequest('Chat not found'),
            -5: ChatMigrated(-100),
            -6: NetworkError('down'),
        }
        if isinstance(answers[chat], Exception):
            raise answers[chat]
        return answers[chat]

    bot = mocker.AsyncMock(id=42)
    bot.get_chat_member.side_effect = get_chat_member
    bot.get_chat.return_value = mocker.Mock(title='Resenha')
    return bot


@pytest.mark.anyio
async def test_keeps_only_the_groups_the_bot_is_still_in(bot):
    assert await groups(bot, ['-1', '-2', '-3', '-4', '-5']) == {'-1': 'Resenha'}


@pytest.mark.anyio
async def test_an_outage_is_not_a_way_out(bot):
    with pytest.raises(NetworkError):
        await groups(bot, ['-1', '-6'])


@pytest.mark.anyio
async def test_names_and_leaves_a_group(bot):
    assert await group_name(bot, '-1') == 'Resenha'
    await leave(bot, '-1')

    bot.get_chat.assert_awaited_once_with(-1)
    bot.leave_chat.assert_awaited_once_with(-1)
