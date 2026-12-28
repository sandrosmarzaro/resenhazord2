from pathlib import Path

import pytest

from bot.domain.builders.reply import Reply
from bot.domain.models.command.command_data import CommandData
from bot.domain.models.contents.media_source import held
from bot.domain.models.contents.message import (
    AudioContent,
    BotMessage,
    Buffer,
    ImageContent,
    MediaUrl,
    SpooledFile,
    TextContent,
)


def _make_data(**kwargs) -> CommandData:
    defaults = {
        'text': ',test',
        'jid': '120363000@g.us',
        'sender_jid': '5511900000001@s.whatsapp.net',
        'participant': '5511900000001@s.whatsapp.net',
        'is_group': True,
        'message_id': 'MSG_1',
    }
    defaults.update(kwargs)
    return CommandData(**defaults)


class TestReplyText:
    def test_build_text_message(self):
        data = _make_data(expiration=86400)
        msg = Reply.to(data).text('hello')

        assert msg.jid == data.jid
        assert isinstance(msg.content, TextContent)
        assert msg.content.text == 'hello'
        assert msg.quoted_message_id == 'MSG_1'
        assert msg.expiration == 86400


class TestReplyTextWith:
    def test_build_text_with_mentions(self):
        data = _make_data()
        mentions = ['123@s.whatsapp.net']
        msg = Reply.to(data).text('hello @123', mentions)

        assert isinstance(msg.content, TextContent)
        assert msg.content.text == 'hello @123'
        assert msg.content.mentions == mentions


class TestReplyImage:
    def test_build_image_with_view_once(self):
        data = _make_data()
        msg = Reply.to(data).image('https://example.com/img.jpg')

        assert isinstance(msg.content, ImageContent)
        assert msg.content.source.url == 'https://example.com/img.jpg'
        assert msg.content.view_once is True

    def test_include_caption(self):
        data = _make_data()
        msg = Reply.to(data).image('https://example.com/img.jpg', 'caption')

        assert isinstance(msg.content, ImageContent)
        assert msg.content.caption == 'caption'


class TestReplyImageBuffer:
    def test_build_image_buffer_with_view_once(self):
        data = _make_data()
        buffer = b'fake-image'
        msg = Reply.to(data).image(buffer, 'cap')

        assert isinstance(msg.content, ImageContent)
        assert isinstance(msg.content.source, Buffer)
        assert msg.content.source.data == buffer
        assert msg.content.caption == 'cap'
        assert msg.content.view_once is True

    def test_image_buffer_can_skip_view_once(self):
        msg = Reply.to(_make_data()).image(b'fake-image', view_once=False)

        assert msg.content.view_once is False


class TestReplySend:
    def test_carries_any_content_to_the_same_chat(self):
        content = AudioContent(MediaUrl('https://example.com/audio.mp3'))

        message = Reply.to(_make_data()).send(content)

        assert message == BotMessage('120363000@g.us', content, quoted_message_id='MSG_1')

    @pytest.mark.parametrize(
        ('data', 'source'),
        [(b'video', Buffer(b'video')), (Path('v.mp4'), SpooledFile(Path('v.mp4')))],
        ids=['bytes', 'file'],
    )
    def test_a_download_stays_where_it_is_held(self, data, source):
        assert held(data) == source


class TestReplyOptions:
    def test_undefined_expiration(self):
        data = _make_data()
        msg = Reply.to(data).text('hi')

        assert msg.expiration is None
