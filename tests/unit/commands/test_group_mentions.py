import pytest

from bot.domain.commands.group.group_mentions import GroupMentionsCommand
from bot.domain.models.chats.removal_targets import RemovalTargets
from bot.domain.services.group.group_mentions import GroupMentionsService
from bot.domain.services.group.mention_nicknames import MentionNicknames
from tests.factories.command_data import GroupCommandDataFactory, PrivateCommandDataFactory

CHAT_JID = '120363044041082732@g.us'
SENDER_JID = '5511999990000@s.whatsapp.net'


@pytest.fixture
def mock_service(mocker):
    return mocker.AsyncMock(spec=GroupMentionsService)


@pytest.fixture
def nicknames(mocker):
    nicknames = mocker.AsyncMock(spec=MentionNicknames)
    nicknames.name_of.side_effect = lambda _chat, typed: {'league': 'lol'}.get(typed, typed)
    nicknames.drop.return_value = None
    return nicknames


@pytest.fixture
def command(mock_service, nicknames):
    return GroupMentionsCommand(service=mock_service, nicknames=nicknames)


class TestMatches:
    @pytest.mark.parametrize(
        ('text', 'expected'),
        [
            (',grupo', True),
            (', grupo', True),
            (', GRUPO', True),
            (', grupo create test', True),
            (', grupo list', True),
            (', grupo devs', True),
            ('grupo', False),
            ('hello', False),
        ],
    )
    def test_matches(self, command, text, expected):
        assert command.matches(text) is expected


class TestGroupOnly:
    @pytest.mark.anyio
    async def test_rejects_private_chat(self, command):
        data = PrivateCommandDataFactory.build(text=',grupo list')

        messages = await command.run(data)

        assert len(messages) == 1
        assert 'só funciona em grupo' in messages[0].content.text


class TestCreate:
    @pytest.mark.anyio
    async def test_create_success(self, command, mock_service):
        mock_service.create.return_value = {'ok': True, 'group_name': 'devs'}
        data = GroupCommandDataFactory.build(
            text=',grupo create devs',
            jid=CHAT_JID,
            sender_jid=SENDER_JID,
        )

        messages = await command.run(data)

        assert 'devs' in messages[0].content.text
        assert 'criado com sucesso' in messages[0].content.text

    @pytest.mark.anyio
    async def test_create_duplicate(self, command, mock_service):
        mock_service.create.return_value = {
            'ok': False,
            'message': 'Já existe um grupo com o nome *devs* 😔',
        }
        data = GroupCommandDataFactory.build(text=',grupo create devs', jid=CHAT_JID)

        messages = await command.run(data)

        assert 'Já existe' in messages[0].content.text

    @pytest.mark.anyio
    async def test_create_no_name(self, command, mock_service):
        data = GroupCommandDataFactory.build(text=',grupo create', jid=CHAT_JID)

        messages = await command.run(data)

        assert 'Cadê o nome' in messages[0].content.text
        mock_service.create.assert_not_called()

    @pytest.mark.anyio
    async def test_create_name_too_long(self, command, mock_service):
        data = GroupCommandDataFactory.build(
            text=',grupo create nomemuuuuiiitolongo',
            jid=CHAT_JID,
        )

        messages = await command.run(data)

        assert 'tamanho' in messages[0].content.text
        mock_service.create.assert_not_called()

    @pytest.mark.anyio
    async def test_create_reserved_name(self, command, mock_service):
        data = GroupCommandDataFactory.build(text=',grupo create list', jid=CHAT_JID)

        messages = await command.run(data)

        assert 'comando' in messages[0].content.text
        mock_service.create.assert_not_called()

    @pytest.mark.anyio
    async def test_create_name_with_space(self, command, mock_service):
        data = GroupCommandDataFactory.build(text=',grupo create dev ops', jid=CHAT_JID)

        messages = await command.run(data)

        # "dev ops" contains space -> validation error
        assert 'espaço' in messages[0].content.text


class TestRename:
    @pytest.mark.anyio
    async def test_rename_success(self, command, mock_service):
        mock_service.rename.return_value = {
            'ok': True,
            'old_name': 'devs',
            'new_name': 'eng',
        }
        data = GroupCommandDataFactory.build(text=',grupo rename devs eng', jid=CHAT_JID)

        messages = await command.run(data)

        assert 'renomeado' in messages[0].content.text
        assert 'devs' in messages[0].content.text
        assert 'eng' in messages[0].content.text

    @pytest.mark.anyio
    async def test_rename_refuses_a_reserved_name(self, command, mock_service):
        [message] = await command.run(
            GroupCommandDataFactory.build(text=',grupo rename devs list', jid=CHAT_JID)
        )

        assert message.content.text == 'O nome do grupo não pode ser um comando!'
        mock_service.rename.assert_not_awaited()

    @pytest.mark.anyio
    async def test_rename_missing_names(self, command, mock_service):
        data = GroupCommandDataFactory.build(text=',grupo rename devs', jid=CHAT_JID)

        messages = await command.run(data)

        assert 'Cadê os nomes' in messages[0].content.text


class TestDelete:
    @pytest.mark.anyio
    async def test_delete_success(self, command, mock_service):
        mock_service.delete.return_value = {'ok': True, 'group_name': 'devs'}
        data = GroupCommandDataFactory.build(text=',grupo delete devs', jid=CHAT_JID)

        messages = await command.run(data)

        assert 'deletado com sucesso' in messages[0].content.text

    @pytest.mark.anyio
    async def test_delete_no_name(self, command, mock_service):
        data = GroupCommandDataFactory.build(text=',grupo delete', jid=CHAT_JID)

        messages = await command.run(data)

        assert 'Cadê o nome' in messages[0].content.text

    @pytest.mark.anyio
    async def test_delete_not_found(self, command, mock_service):
        mock_service.delete.return_value = {
            'ok': False,
            'message': 'Não existe um grupo com o nome *devs* 😔',
        }
        data = GroupCommandDataFactory.build(text=',grupo delete devs', jid=CHAT_JID)

        messages = await command.run(data)

        assert 'Não existe' in messages[0].content.text


class TestList:
    @pytest.mark.anyio
    async def test_list_all(self, command, mock_service):
        mock_service.list_all.return_value = {
            'ok': True,
            'groups': [{'name': 'devs'}, {'name': 'design'}],
        }
        data = GroupCommandDataFactory.build(text=',grupo list', jid=CHAT_JID)

        messages = await command.run(data)

        assert 'GRUPOS' in messages[0].content.text
        assert 'devs' in messages[0].content.text
        assert 'design' in messages[0].content.text

    @pytest.mark.anyio
    async def test_list_all_empty(self, command, mock_service):
        mock_service.list_all.return_value = {
            'ok': False,
            'message': 'Você não tem grupos 😔',
        }
        data = GroupCommandDataFactory.build(text=',grupo list', jid=CHAT_JID)

        messages = await command.run(data)

        assert 'não tem grupos' in messages[0].content.text

    @pytest.mark.anyio
    async def test_list_one(self, command, mock_service):
        mock_service.list_one.return_value = {
            'ok': True,
            'name': 'devs',
            'participants': ['5511999990000@s.whatsapp.net', '5511999990001@s.whatsapp.net'],
        }
        data = GroupCommandDataFactory.build(text=',grupo list devs', jid=CHAT_JID)

        messages = await command.run(data)

        assert 'DEVS' in messages[0].content.text
        assert '1º @5511999990000' in messages[0].content.text
        assert '2º @5511999990001' in messages[0].content.text
        assert messages[0].content.mentions is not None


class TestAdd:
    @pytest.mark.anyio
    async def test_add_self(self, command, mock_service):
        mock_service.add.return_value = {
            'ok': True,
            'group_name': 'devs',
            'self_only': True,
        }
        data = GroupCommandDataFactory.build(
            text=',grupo add devs',
            jid=CHAT_JID,
            sender_jid=SENDER_JID,
        )

        messages = await command.run(data)

        assert 'Você foi adicionado' in messages[0].content.text

    @pytest.mark.anyio
    async def test_add_others(self, command, mock_service):
        mock_service.add.return_value = {
            'ok': True,
            'group_name': 'devs',
            'self_only': False,
        }
        data = GroupCommandDataFactory.build(
            text=',grupo add devs @5511999990001',
            jid=CHAT_JID,
            sender_jid=SENDER_JID,
            mentioned_jids=['5511999990001@s.whatsapp.net'],
        )

        messages = await command.run(data)

        assert 'Participantes adicionados' in messages[0].content.text

    @pytest.mark.anyio
    async def test_add_no_name(self, command, mock_service):
        data = GroupCommandDataFactory.build(text=',grupo add', jid=CHAT_JID)

        messages = await command.run(data)

        assert 'Cadê o nome' in messages[0].content.text


class TestExit:
    @pytest.mark.anyio
    async def test_exit_self(self, command, mock_service):
        mock_service.exit.return_value = {
            'ok': True,
            'group_name': 'devs',
            'self_only': True,
        }
        data = GroupCommandDataFactory.build(
            text=',grupo exit devs',
            jid=CHAT_JID,
            sender_jid=SENDER_JID,
        )

        messages = await command.run(data)

        assert 'Você foi removido' in messages[0].content.text

    @pytest.mark.anyio
    async def test_exit_by_indices(self, command, mock_service):
        mock_service.exit.return_value = {
            'ok': True,
            'group_name': 'devs',
            'self_only': False,
        }
        data = GroupCommandDataFactory.build(
            text=',grupo exit devs 1 3',
            jid=CHAT_JID,
            sender_jid=SENDER_JID,
        )

        messages = await command.run(data)

        assert 'Participantes removidos' in messages[0].content.text
        mock_service.exit.assert_called_once()
        targets = mock_service.exit.call_args[0][3]
        assert targets.indices == [1, 3]

    @pytest.mark.anyio
    async def test_exit_by_ordinal_indices(self, command, mock_service):
        mock_service.exit.return_value = {
            'ok': True,
            'group_name': 'devs',
            'self_only': False,
        }
        data = GroupCommandDataFactory.build(
            text=',grupo exit devs 1º 3º',
            jid=CHAT_JID,
            sender_jid=SENDER_JID,
        )

        await command.run(data)

        targets = mock_service.exit.call_args[0][3]
        assert targets.indices == [1, 3]

    @pytest.mark.anyio
    async def test_exit_by_mention_passes_mentioned_jids(self, command, mock_service):
        mock_service.exit.return_value = {
            'ok': True,
            'group_name': 'devs',
            'self_only': False,
        }
        target_jid = '5511988887777@s.whatsapp.net'
        data = GroupCommandDataFactory.build(
            text=',grupo exit devs @5511988887777',
            jid=CHAT_JID,
            sender_jid=SENDER_JID,
            mentioned_jids=[target_jid],
        )

        messages = await command.run(data)

        assert 'Participantes removidos' in messages[0].content.text
        targets = mock_service.exit.call_args[0][3]
        assert targets.mentioned == [target_jid]

    @pytest.mark.anyio
    async def test_exit_when_arg_collides_with_other_keyword(self, command, mock_service):
        mock_service.exit.return_value = {
            'ok': False,
            'message': 'Não existe um grupo com o nome *list* 😔',
        }
        data = GroupCommandDataFactory.build(
            text=',grupo exit list',
            jid=CHAT_JID,
            sender_jid=SENDER_JID,
        )

        await command.run(data)

        mock_service.exit.assert_called_once()
        mock_service.list_one.assert_not_called()
        assert mock_service.exit.call_args[0][1] == 'list'

    @pytest.mark.anyio
    async def test_exit_no_name(self, command, mock_service):
        data = GroupCommandDataFactory.build(text=',grupo exit', jid=CHAT_JID)

        messages = await command.run(data)

        assert 'Cadê o nome' in messages[0].content.text


class TestMention:
    @pytest.mark.anyio
    async def test_mention_group(self, command, mock_service):
        mock_service.mention.return_value = {
            'ok': True,
            'participants': ['5511999990000@s.whatsapp.net', '5511999990001@s.whatsapp.net'],
        }
        data = GroupCommandDataFactory.build(text=',grupo devs', jid=CHAT_JID)

        messages = await command.run(data)

        assert '@5511999990000' in messages[0].content.text
        assert '@5511999990001' in messages[0].content.text
        assert messages[0].content.mentions is not None

    @pytest.mark.anyio
    async def test_mention_with_text(self, command, mock_service):
        mock_service.mention.return_value = {
            'ok': True,
            'participants': ['5511999990000@s.whatsapp.net'],
        }
        data = GroupCommandDataFactory.build(text=',grupo devs ola galera', jid=CHAT_JID)

        messages = await command.run(data)

        assert 'ola galera' in messages[0].content.text
        assert '@5511999990000' in messages[0].content.text

    @pytest.mark.anyio
    async def test_mention_not_found(self, command, mock_service):
        mock_service.mention.return_value = {
            'ok': False,
            'message': 'Não existe um grupo com o nome *xpto* 😔',
        }
        data = GroupCommandDataFactory.build(text=',grupo xpto', jid=CHAT_JID)

        messages = await command.run(data)

        assert 'Não existe' in messages[0].content.text


class TestCaseInsensitive:
    @pytest.mark.anyio
    async def test_mention_lowercases_group_name(self, command, mock_service):
        mock_service.mention.return_value = {'ok': True, 'participants': []}
        data = GroupCommandDataFactory.build(text=',grupo DEVS', jid=CHAT_JID)

        await command.run(data)

        mock_service.mention.assert_called_once_with(CHAT_JID, 'devs')

    @pytest.mark.anyio
    async def test_create_lowercases_group_name(self, command, mock_service):
        mock_service.create.return_value = {'ok': True, 'group_name': 'devs'}
        data = GroupCommandDataFactory.build(
            text=',grupo create DEVS',
            jid=CHAT_JID,
            sender_jid=SENDER_JID,
        )

        await command.run(data)

        mock_service.create.assert_called_once_with(CHAT_JID, SENDER_JID, 'devs', [])

    @pytest.mark.anyio
    async def test_add_lowercases_group_name(self, command, mock_service):
        mock_service.add.return_value = {
            'ok': True,
            'group_name': 'devs',
            'self_only': True,
        }
        data = GroupCommandDataFactory.build(
            text=',grupo add DEVS',
            jid=CHAT_JID,
            sender_jid=SENDER_JID,
        )

        await command.run(data)

        mock_service.add.assert_called_once_with(CHAT_JID, 'devs', SENDER_JID, [])

    @pytest.mark.anyio
    async def test_delete_lowercases_group_name(self, command, mock_service):
        mock_service.delete.return_value = {'ok': True, 'group_name': 'devs'}
        data = GroupCommandDataFactory.build(text=',grupo delete DEVS', jid=CHAT_JID)

        await command.run(data)

        mock_service.delete.assert_called_once_with(CHAT_JID, 'devs')

    @pytest.mark.anyio
    async def test_list_one_lowercases_group_name(self, command, mock_service):
        mock_service.list_one.return_value = {
            'ok': True,
            'name': 'devs',
            'participants': [],
        }
        data = GroupCommandDataFactory.build(text=',grupo list DEVS', jid=CHAT_JID)

        await command.run(data)

        mock_service.list_one.assert_called_once_with(CHAT_JID, 'devs')

    @pytest.mark.anyio
    async def test_exit_lowercases_group_name(self, command, mock_service):
        mock_service.exit.return_value = {
            'ok': True,
            'group_name': 'devs',
            'self_only': True,
        }
        data = GroupCommandDataFactory.build(
            text=',grupo exit DEVS',
            jid=CHAT_JID,
            sender_jid=SENDER_JID,
        )

        await command.run(data)

        mock_service.exit.assert_called_once_with(CHAT_JID, 'devs', SENDER_JID, RemovalTargets())

    @pytest.mark.anyio
    async def test_rename_lowercases_group_names(self, command, mock_service):
        mock_service.rename.return_value = {
            'ok': True,
            'old_name': 'devs',
            'new_name': 'eng',
        }
        data = GroupCommandDataFactory.build(
            text=',grupo rename DEVS ENG',
            jid=CHAT_JID,
        )

        await command.run(data)

        mock_service.rename.assert_called_once_with(CHAT_JID, 'devs', 'eng')


class TestStripJid:
    @pytest.mark.parametrize(
        ('jid', 'expected'),
        [
            ('5511999990000@s.whatsapp.net', '5511999990000'),
            ('5511999990000@lid', '5511999990000'),
            ('5511999990000', '5511999990000'),
        ],
    )
    def test_strip_jid(self, jid, expected):
        from bot.domain.shared.jid import strip_jid

        assert strip_jid(jid) == expected


class TestAlias:
    @pytest.mark.anyio
    async def test_gives_a_list_another_name(self, command, nicknames):
        nicknames.give.return_value = 'feito'
        data = GroupCommandDataFactory.build(text=',grupo alias LoL League', jid=CHAT_JID)

        [message] = await command.run(data)

        nicknames.give.assert_awaited_once_with(CHAT_JID, 'lol', 'league')
        assert message.content.text == 'feito'

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('text', 'reply'),
        [
            (',grupo alias lol', 'Manda assim'),
            (',grupo alias lol list', 'não pode ser um comando'),
            (',grupo alias lol um dois', 'não pode ter espaço'),
        ],
    )
    async def test_refuses_what_is_no_name(self, command, nicknames, text, reply):
        [message] = await command.run(GroupCommandDataFactory.build(text=text))

        assert reply in message.content.text
        nicknames.give.assert_not_awaited()

    @pytest.mark.anyio
    async def test_deleting_a_nickname_keeps_the_list(self, command, mock_service, nicknames):
        nicknames.drop.return_value = 'lol'

        [message] = await command.run(GroupCommandDataFactory.build(text=',grupo delete league'))

        assert message.content.text == 'O grupo *lol* perdeu o apelido *league*! 🎉'
        mock_service.delete.assert_not_awaited()

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('text', 'method', 'position'),
        [
            (',grupo league bora', 'mention', 1),
            (',grupo add league', 'add', 1),
            (',grupo exit league', 'exit', 1),
            (',grupo list league', 'list_one', 1),
            (',grupo rename league cs', 'rename', 1),
        ],
    )
    async def test_a_nickname_reaches_the_list(self, command, mock_service, text, method, position):
        called = getattr(mock_service, method)
        called.return_value = {'ok': False, 'message': 'x'}

        await command.run(GroupCommandDataFactory.build(text=text))

        assert called.await_args.args[position] == 'lol'

    @pytest.mark.anyio
    async def test_the_list_shows_the_nicknames(self, command, mock_service):
        groups = [
            {'name': 'lol', 'participants': [], 'nicknames': ['league', 'lolzin']},
            {'name': 'cs', 'participants': [], 'nicknames': []},
        ]
        mock_service.list_all.return_value = {'ok': True, 'groups': groups}

        [message] = await command.run(GroupCommandDataFactory.build(text=',grupo list'))

        assert message.content.text.endswith('- _lol_ (league, lolzin)\n- _cs_')
