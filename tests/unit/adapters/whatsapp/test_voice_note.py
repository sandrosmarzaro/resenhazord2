import httpx
import pytest

from bot.adapters.whatsapp.voice_note import VoiceNote
from bot.domain.exceptions import VoiceNoteError
from bot.domain.models.contents.message import (
    AudioContent,
    BotMessage,
    Buffer,
    ImageContent,
    MediaUrl,
)

FFMPEG = 'bot.infrastructure.outside.child_process.asyncio.create_subprocess_exec'
VOICE = AudioContent(Buffer(b'ogg'), mimetype=VoiceNote.MIMETYPE)


def status(content) -> BotMessage:
    return BotMessage(jid='g@g.us', content=content, group_status=True)


class TestForStatus:
    @pytest.mark.anyio
    async def test_encodes_status_audio_as_an_opus_voice_note(self, mock_subprocess):
        ffmpeg = mock_subprocess(FFMPEG, calls=[(b'ogg', b'', 0)])

        message = await VoiceNote.for_status(status(AudioContent(Buffer(b'mp3'))))

        args = ffmpeg.call_args.args
        assert message.content == VOICE
        assert args[args.index('-i') + 2 :] == (
            '-t',
            '600',
            '-vn',
            '-ac',
            '1',
            '-ar',
            '48000',
            '-c:a',
            'libopus',
            '-b:a',
            '64k',
            '-f',
            'ogg',
            'pipe:1',
        )

    @pytest.mark.anyio
    async def test_opens_only_local_audio_containers(self, mock_subprocess):
        ffmpeg = mock_subprocess(FFMPEG, calls=[(b'ogg', b'', 0)])

        await VoiceNote.for_status(status(AudioContent(Buffer(b'#EXTM3U'))))

        args = ffmpeg.call_args.args
        assert args[: args.index('-i')] == (
            'ffmpeg',
            '-v',
            'error',
            '-protocol_whitelist',
            'file',
            '-format_whitelist',
            'mp3,ogg,mov,wav,aac,flac,matroska,amr',
        )

    @pytest.mark.anyio
    async def test_downloads_status_audio_from_its_url_first(self, mock_subprocess, respx_mock):
        respx_mock.get('https://cdn.example.com/song.mp3').mock(
            return_value=httpx.Response(200, content=b'mp3')
        )
        mock_subprocess(FFMPEG, calls=[(b'ogg', b'', 0)])

        message = await VoiceNote.for_status(
            status(AudioContent(MediaUrl('https://cdn.example.com/song.mp3')))
        )

        assert message.content == VOICE

    @pytest.mark.anyio
    async def test_leaves_chat_audio_alone(self, mock_subprocess):
        ffmpeg = mock_subprocess(FFMPEG, calls=[])
        audio = AudioContent(Buffer(b'mp3'))

        message = await VoiceNote.for_status(BotMessage(jid='g@g.us', content=audio))

        assert message.content is audio
        ffmpeg.assert_not_called()

    @pytest.mark.anyio
    async def test_leaves_other_status_media_alone(self, mock_subprocess):
        ffmpeg = mock_subprocess(FFMPEG, calls=[])
        image = ImageContent(Buffer(b'jpg'), view_once=False)

        message = await VoiceNote.for_status(status(image))

        assert message.content is image
        ffmpeg.assert_not_called()


class TestErrors:
    @pytest.mark.anyio
    async def test_raises_when_ffmpeg_cannot_encode(self, mock_subprocess):
        mock_subprocess(FFMPEG, calls=[(b'', b'Invalid data found', 1)])
        message = status(AudioContent(Buffer(b'not audio')))

        with pytest.raises(VoiceNoteError):
            await VoiceNote.for_status(message)
