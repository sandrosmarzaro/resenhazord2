import pytest

from bot.domain.builders.reply import Reply
from bot.domain.commands.base import Command
from bot.domain.models.command.config import ArgType, Category, CommandConfig, Flag, Platform
from bot.domain.models.contents.message import Buffer, VideoContent
from tests.factories.command_data import GroupCommandDataFactory, PrivateCommandDataFactory


class PhotoCommand(Command):
    def __init__(self) -> None:
        super().__init__()
        self.executed = False

    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='foto', flags=[Flag.SHOW], category=Category.RANDOM, platforms=[Platform.ALL]
        )

    @property
    def menu_description(self) -> str:
        return 'Foto.'

    async def execute(self, data, parsed):
        self.executed = True
        return [Reply.to(data).image('https://example.com/foto.jpg', 'legenda')]


class VideoCommand(Command):
    @property
    def config(self) -> CommandConfig:
        return CommandConfig(
            name='video',
            flags=[Flag.SHOW, Flag.DM],
            args=ArgType.OPTIONAL,
            category=Category.DOWNLOAD,
            platforms=[Platform.ALL],
            status_keeps_chat=True,
        )

    @property
    def menu_description(self) -> str:
        return 'Vídeo.'

    async def execute(self, data, parsed):
        if parsed.rest == 'nada':
            return [Reply.to(data).text('Não achei nada')]
        return [Reply.to(data).send(VideoContent(Buffer(b'mp4'), 'legenda'))]


class QuoteCommand(Command):
    @property
    def config(self) -> CommandConfig:
        return CommandConfig(name='frase', flags=[Flag.SHOW], platforms=[Platform.ALL])

    @property
    def menu_description(self) -> str:
        return 'Frase.'

    async def execute(self, data, parsed):
        return [Reply.to(data).text('Bom dia')]


@pytest.fixture
def command():
    return PhotoCommand()


@pytest.fixture
def video_command():
    return VideoCommand()


class TestConfig:
    def test_a_command_with_show_also_takes_status(self):
        config = CommandConfig(name='foto', flags=[Flag.SHOW])

        assert config.flags == [Flag.SHOW, Flag.STATUS]

    def test_a_command_without_show_does_not(self):
        config = CommandConfig(name='oi', flags=[Flag.DM])

        assert config.flags == [Flag.DM]


class TestInWhatsAppGroup:
    @pytest.mark.anyio
    async def test_marks_the_reply_as_a_group_status(self, command):
        [message] = await command.run(GroupCommandDataFactory.build(text=',foto status'))

        assert message.to_dict()['group_status'] is True

    @pytest.mark.anyio
    async def test_drops_view_once_since_a_status_cannot_be(self, command):
        [message] = await command.run(GroupCommandDataFactory.build(text=',foto status'))

        assert message.content.view_once is False

    @pytest.mark.anyio
    async def test_posts_a_text_reply_to_the_status_as_it_is(self):
        [message] = await QuoteCommand().run(GroupCommandDataFactory.build(text=',frase status'))

        assert (message.content.text, message.group_status) == ('Bom dia', True)

    @pytest.mark.anyio
    async def test_leaves_the_reply_in_the_chat_without_the_flag(self, command):
        [message] = await command.run(GroupCommandDataFactory.build(text=',foto'))

        assert 'group_status' not in message.to_dict()


class TestOutsideWhatsAppGroup:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        'data',
        [
            PrivateCommandDataFactory.build(text=',foto status'),
            GroupCommandDataFactory.build(text=',foto status', platform=Platform.TELEGRAM),
        ],
        ids=['whatsapp-private', 'telegram-group'],
    )
    async def test_answers_that_status_only_works_in_a_group(self, command, data):
        [message] = await command.run(data)

        assert message.content.text == Command.STATUS_ONLY_IN_GROUPS
        assert command.executed is False


class TestStatusKeepsChat:
    @pytest.mark.anyio
    async def test_sends_the_video_to_the_chat_and_to_the_group_status(self, video_command):
        chat, status = await video_command.run(GroupCommandDataFactory.build(text=',video status'))

        assert ('group_status' in chat.to_dict(), status.to_dict()['group_status']) == (False, True)

    @pytest.mark.anyio
    async def test_keeps_view_once_on_the_chat_copy_only(self, video_command):
        chat, status = await video_command.run(GroupCommandDataFactory.build(text=',video status'))

        assert (chat.content.view_once, status.content.view_once) == (True, False)

    @pytest.mark.anyio
    async def test_show_keeps_the_chat_copy_too(self, video_command):
        chat, _ = await video_command.run(GroupCommandDataFactory.build(text=',video show status'))

        assert chat.content.view_once is False

    @pytest.mark.anyio
    async def test_both_copies_share_one_video(self, video_command):
        chat, status = await video_command.run(GroupCommandDataFactory.build(text=',video status'))

        assert status.content.source.data is chat.content.source.data
        assert status.content.caption == chat.content.caption == 'legenda'

    @pytest.mark.anyio
    async def test_dm_moves_the_chat_copy_and_leaves_the_status_in_the_group(self, video_command):
        data = GroupCommandDataFactory.build(text=',video dm status')

        chat, status = await video_command.run(data)

        assert (chat.jid, status.jid) == (data.participant, data.jid)

    @pytest.mark.anyio
    async def test_posts_no_text_reply_to_the_status(self, video_command):
        [message] = await video_command.run(
            GroupCommandDataFactory.build(text=',video status nada')
        )

        assert (message.content.text, message.group_status) == ('Não achei nada', False)

    @pytest.mark.anyio
    async def test_answers_that_status_only_works_in_a_group(self, video_command):
        [message] = await video_command.run(PrivateCommandDataFactory.build(text=',video status'))

        assert message.content.text == Command.STATUS_ONLY_IN_GROUPS
