import io
from pathlib import Path

import httpx
import pytest
from telegram import (
    Bot,
    ChatMemberBanned,
    ChatMemberLeft,
    ChatMemberMember,
    ChatMemberOwner,
    ChatMemberRestricted,
    ChatPermissions,
    InputFile,
    User,
)
from telegram.constants import ChatAction, ParseMode
from telegram.error import BadRequest

from bot.adapters.telegram.adapter import TelegramBotAdapter
from bot.domain.models.people.member_session import MemberRole
from bot.ports.platform.telegram_port import TelegramKind, TelegramOutbound

TOKEN = '123:abc'
SEND_VIDEO_URL = f'https://api.telegram.org/bot{TOKEN}/sendVideo'
SENT = {'ok': True, 'result': {'message_id': 7, 'date': 0, 'chat': {'id': 1, 'type': 'private'}}}
TOO_LARGE = {'ok': False, 'error_code': 400, 'description': 'Bad Request: file is too big'}
PERSON = User(id=42, first_name='Ana', is_bot=False)

WHOLE_FILE = -1


def _restricted(*, is_member: bool) -> ChatMemberRestricted:
    permissions = dict.fromkeys(ChatPermissions.no_permissions().to_dict(), False)
    return ChatMemberRestricted(PERSON, is_member=is_member, until_date=0, **permissions)


class _ReadLog(io.FileIO):
    def __init__(self, path: Path, reads: list[int]) -> None:
        super().__init__(path, 'rb')
        self._reads = reads

    def read(self, size: int = WHOLE_FILE) -> bytes:
        self._reads.append(size)
        return super().read(size)


@pytest.fixture
def bot(mocker):
    return mocker.AsyncMock(spec=Bot)


@pytest.fixture
def adapter(bot):
    return TelegramBotAdapter(bot)


class TestSend:
    @pytest.mark.anyio
    async def test_returns_the_id_of_the_text_it_sent(self, adapter, bot, mocker):
        bot.send_message.return_value = mocker.MagicMock(message_id=42)

        sent = await adapter.send(TelegramOutbound(kind=TelegramKind.TEXT, chat_id=1, text='hi'))

        assert sent == '42'

    @pytest.mark.anyio
    async def test_returns_the_id_of_the_media_it_sent(self, adapter, bot, mocker):
        bot.send_photo.return_value = mocker.MagicMock(message_id=43)

        sent = await adapter.send(
            TelegramOutbound(kind=TelegramKind.PHOTO, chat_id=1, url='https://x/y.png')
        )

        assert sent == '43'

    @pytest.mark.anyio
    async def test_text_routes_to_send_message(self, adapter, bot):
        await adapter.send(TelegramOutbound(kind=TelegramKind.TEXT, chat_id=1, text='hi'))

        bot.send_message.assert_called_once_with(chat_id=1, text='hi', parse_mode=ParseMode.HTML)

    @pytest.mark.anyio
    async def test_photo_with_url_passes_url(self, adapter, bot):
        await adapter.send(
            TelegramOutbound(kind=TelegramKind.PHOTO, chat_id=1, url='https://x/y.png')
        )

        bot.send_photo.assert_called_once_with(chat_id=1, photo='https://x/y.png')

    @pytest.mark.anyio
    async def test_photo_with_buffer_and_filename_wraps_input_file(self, adapter, bot):
        await adapter.send(
            TelegramOutbound(
                kind=TelegramKind.PHOTO, chat_id=1, buffer=b'bytes', filename='image.png'
            )
        )

        bot.send_photo.assert_called_once()
        kwargs = bot.send_photo.call_args.kwargs
        assert kwargs['chat_id'] == 1
        assert isinstance(kwargs['photo'], InputFile)

    @pytest.mark.anyio
    async def test_caption_sent_when_text_on_media(self, adapter, bot):
        await adapter.send(
            TelegramOutbound(kind=TelegramKind.PHOTO, chat_id=1, url='https://x/y.png', text='cap')
        )

        kwargs = bot.send_photo.call_args.kwargs
        assert kwargs['caption'] == 'cap'
        assert kwargs['parse_mode'] == ParseMode.HTML

    @pytest.mark.anyio
    async def test_sticker_ignores_caption(self, adapter, bot):
        await adapter.send(
            TelegramOutbound(kind=TelegramKind.STICKER, chat_id=1, buffer=b'bytes', text='ignored')
        )

        kwargs = bot.send_sticker.call_args.kwargs
        assert 'caption' not in kwargs

    @pytest.mark.anyio
    async def test_voice_routes_to_send_voice(self, adapter, bot):
        await adapter.send(TelegramOutbound(kind=TelegramKind.VOICE, chat_id=1, buffer=b'bytes'))

        kwargs = bot.send_voice.call_args.kwargs
        assert kwargs['chat_id'] == 1
        assert isinstance(kwargs['voice'], (bytes, InputFile))

    @pytest.mark.anyio
    async def test_missing_url_and_buffer_raises(self, adapter):
        with pytest.raises(ValueError, match='missing both url and buffer'):
            await adapter.send(TelegramOutbound(kind=TelegramKind.PHOTO, chat_id=1))


class TestSendSpooledVideo:
    @pytest.fixture
    def adapter(self):
        return TelegramBotAdapter(Bot(TOKEN))

    @pytest.fixture
    def spooled(self, tmp_path):
        path = tmp_path / 'video'
        path.write_bytes(b'spooled-video')
        return path

    @pytest.fixture
    def opened(self, mocker):
        return mocker.spy(Path, 'open')

    @staticmethod
    def _outbound(path: Path) -> TelegramOutbound:
        return TelegramOutbound(kind=TelegramKind.VIDEO, chat_id=1, filename='video.mp4', path=path)

    @pytest.mark.anyio
    async def test_streams_the_video_from_the_spool_in_chunks(
        self, adapter, spooled, respx_mock, mocker
    ):
        route = respx_mock.post(SEND_VIDEO_URL).mock(return_value=httpx.Response(200, json=SENT))
        reads: list[int] = []
        mocker.patch.object(
            Path, 'open', autospec=True, side_effect=lambda path, *_: _ReadLog(path, reads)
        )

        sent = await adapter.send(self._outbound(spooled))

        uploaded = route.calls.last.request.read()
        assert (sent, b'spooled-video' in uploaded, WHOLE_FILE in reads) == ('7', True, False)

    @pytest.mark.anyio
    async def test_removes_the_video_and_closes_it_once_sent(
        self, adapter, spooled, respx_mock, opened
    ):
        respx_mock.post(SEND_VIDEO_URL).mock(return_value=httpx.Response(200, json=SENT))

        await adapter.send(self._outbound(spooled))

        assert (spooled.exists(), opened.spy_return.closed) == (False, True)

    @pytest.mark.anyio
    async def test_removes_the_video_and_closes_it_when_the_upload_fails(
        self, adapter, spooled, respx_mock, opened
    ):
        respx_mock.post(SEND_VIDEO_URL).mock(return_value=httpx.Response(400, json=TOO_LARGE))
        outbound = self._outbound(spooled)

        with pytest.raises(BadRequest):
            await adapter.send(outbound)

        assert (spooled.exists(), opened.spy_return.closed) == (False, True)


class TestSendTyping:
    @pytest.mark.anyio
    async def test_calls_send_chat_action(self, adapter, bot):
        await adapter.send_typing(99)

        bot.send_chat_action.assert_called_once_with(chat_id=99, action=ChatAction.TYPING)


class TestReact:
    @pytest.mark.anyio
    async def test_calls_set_message_reaction_with_emoji(self, adapter, bot):
        await adapter.react(chat_id=7, message_id=42, emoji='\U0001f44d')

        bot.set_message_reaction.assert_called_once()
        kwargs = bot.set_message_reaction.call_args.kwargs
        assert kwargs['chat_id'] == 7
        assert kwargs['message_id'] == 42
        assert kwargs['reaction'][0].emoji == '\U0001f44d'


class TestIsChatAdmin:
    @pytest.mark.anyio
    async def test_true_for_administrator(self, adapter, bot, mocker):
        from telegram.constants import ChatMemberStatus

        bot.get_chat_member.return_value = mocker.MagicMock(status=ChatMemberStatus.ADMINISTRATOR)

        assert await adapter.members.is_admin(10, 20) is True
        bot.get_chat_member.assert_awaited_once_with(10, 20)

    @pytest.mark.anyio
    async def test_true_for_owner(self, adapter, bot, mocker):
        from telegram.constants import ChatMemberStatus

        bot.get_chat_member.return_value = mocker.MagicMock(status=ChatMemberStatus.OWNER)

        assert await adapter.members.is_admin(10, 20) is True

    @pytest.mark.anyio
    async def test_false_for_regular_member(self, adapter, bot, mocker):
        from telegram.constants import ChatMemberStatus

        bot.get_chat_member.return_value = mocker.MagicMock(status=ChatMemberStatus.MEMBER)

        assert await adapter.members.is_admin(10, 20) is False


class TestStanding:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('member', 'standing'),
        [
            (ChatMemberMember(PERSON), MemberRole.MEMBER),
            (ChatMemberLeft(PERSON), None),
            (ChatMemberBanned(PERSON, 0), None),
            (_restricted(is_member=True), MemberRole.MEMBER),
            (_restricted(is_member=False), None),
            (ChatMemberOwner(PERSON, is_anonymous=False), MemberRole.ADMIN),
        ],
        ids=['member', 'left', 'banned', 'restricted', 'restricted and gone', 'owner'],
    )
    async def test_tells_who_the_person_is_in_the_chat(self, adapter, bot, member, standing):
        bot.get_chat_member.return_value = member

        assert await adapter.members.standing('-100', '42') is standing
        bot.get_chat_member.assert_awaited_once_with(-100, 42)
