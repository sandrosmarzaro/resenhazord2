import base64
import json
from dataclasses import replace
from pathlib import Path

import anyio
import pytest
from structlog.testing import capture_logs

from bot.adapters.broker.reply_ceiling import ReplyCeiling
from bot.domain.models.contents.sticker_content import StickerContent
from bot.domain.models.contents.video_content import VideoBufferContent, VideoFileContent
from bot.domain.models.message import BotMessage
from bot.infrastructure.media_links import MediaLinks

MIB = 1024 * 1024


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def links(tmp_path) -> MediaLinks:
    return MediaLinks(base_url='http://core', secret=b's' * 32, spool=tmp_path)


def _video(size: int, *, group_status: bool = False) -> BotMessage:
    return BotMessage(
        jid='g@g.us',
        content=VideoBufferContent(b'v' * size),
        quoted_message_id='ORIG_1',
        expiration=86_400,
        group_status=group_status,
    )


class TestUnderTheCeiling:
    @pytest.mark.anyio
    async def test_keeps_the_reply_as_is(self):
        reply, body = await ReplyCeiling.encode('corr-1', [_video(MIB)])

        assert reply['messages'][0]['content']['type'] == 'video_buffer'
        assert json.loads(body) == reply


class TestOverTheCeiling:
    @pytest.mark.anyio
    async def test_answers_with_a_notice_in_place_of_the_media(self):
        reply, _ = await ReplyCeiling.encode('corr-1', [_video(18 * MIB)])

        [notice] = reply['messages']
        assert notice['content'] == {'type': 'text', 'text': ReplyCeiling.TOO_LARGE_MESSAGE}
        assert (notice['jid'], notice['quoted_message_id'], notice['expiration']) == (
            'g@g.us',
            'ORIG_1',
            86_400,
        )

    @pytest.mark.anyio
    async def test_publishes_a_body_the_gateway_accepts(self):
        _, body = await ReplyCeiling.encode('corr-1', [_video(18 * MIB)])

        assert len(body) <= ReplyCeiling.MAX_BYTES

    @pytest.mark.anyio
    async def test_sends_the_notice_to_the_chat_not_the_group_status(self):
        reply, _ = await ReplyCeiling.encode('corr-1', [_video(18 * MIB, group_status=True)])

        assert 'group_status' not in reply['messages'][0]

    @pytest.mark.anyio
    async def test_counts_every_message_of_the_reply(self):
        reply, _ = await ReplyCeiling.encode('corr-1', [_video(10 * MIB), _video(10 * MIB)])

        assert [message['content']['type'] for message in reply['messages']] == ['text']

    @pytest.mark.anyio
    async def test_logs_the_size_it_refused(self):
        with capture_logs() as logs:
            _, body = await ReplyCeiling.encode('corr-1', [_video(18 * MIB)])

        [log] = [log for log in logs if log['event'] == 'reply_too_large']
        assert log['limit'] == ReplyCeiling.MAX_BYTES
        assert log['bytes'] > ReplyCeiling.MAX_BYTES
        assert len(body) < log['bytes']


class TestStatusCopy:
    @pytest.mark.anyio
    async def test_drops_the_status_copy_when_both_copies_pass_the_ceiling(self):
        chat = _video(10 * MIB)
        status = replace(chat, content=replace(chat.content, view_once=False), group_status=True)

        reply, _ = await ReplyCeiling.encode('corr-1', [chat, status])

        [message] = reply['messages']
        assert ('group_status' in message, len(message['content']['buffer_b64'])) == (
            False,
            len(base64.b64encode(chat.content.data)),
        )

    @pytest.mark.anyio
    async def test_answers_with_a_notice_when_the_chat_copy_alone_passes_it(self):
        chat = _video(20 * MIB)
        status = replace(chat, content=replace(chat.content, view_once=False), group_status=True)

        reply, _ = await ReplyCeiling.encode('corr-1', [chat, status])

        [message] = reply['messages']
        assert message['content']['text'] == ReplyCeiling.TOO_LARGE_MESSAGE


class TestByReference:
    @pytest.mark.anyio
    async def test_sends_large_media_as_a_link_instead_of_its_bytes(self, links):
        reply, _ = await ReplyCeiling.encode('corr-1', [_video(40 * MIB)], links)

        content = reply['messages'][0]['content']
        assert content['type'] == 'video_buffer'
        assert content['url'].startswith('http://core/media/')
        assert 'buffer_b64' not in content

    @pytest.mark.anyio
    async def test_spools_the_bytes_the_link_points_at(self, links, tmp_path):
        await ReplyCeiling.encode('corr-1', [_video(2 * MIB)], links)

        [spooled] = [path async for path in anyio.Path(tmp_path).iterdir()]
        assert await spooled.read_bytes() == b'v' * 2 * MIB

    @pytest.mark.anyio
    async def test_keeps_small_media_inline(self, links):
        reply, _ = await ReplyCeiling.encode('corr-1', [_video(MIB - 1)], links)

        assert 'buffer_b64' in reply['messages'][0]['content']

    @pytest.mark.anyio
    async def test_keeps_a_sticker_inline_since_the_gateway_edits_its_bytes(self, links):
        sticker = BotMessage(jid='g@g.us', content=StickerContent(b's' * 2 * MIB))

        reply, _ = await ReplyCeiling.encode('corr-1', [sticker], links)

        assert 'buffer_b64' in reply['messages'][0]['content']

    @pytest.mark.anyio
    async def test_answers_with_a_notice_past_the_whatsapp_limit(self, links, tmp_path):
        reply, _ = await ReplyCeiling.encode('corr-1', [_video(100 * MIB + 1)], links)

        assert reply['messages'][0]['content']['text'] == ReplyCeiling.TOO_LARGE_MESSAGE
        assert [path async for path in anyio.Path(tmp_path).iterdir()] == []


class TestSpooledDownload:
    @pytest.fixture
    def download(self, tmp_path) -> BotMessage:
        video = tmp_path / 'download.mp4'
        video.write_bytes(b'v' * 1024)
        return BotMessage(jid='g@g.us', content=VideoFileContent(video, caption='Gato'))

    @pytest.mark.anyio
    async def test_links_the_file_without_reading_it(self, links, download, mocker):
        read = mocker.spy(Path, 'read_bytes')

        reply, _ = await ReplyCeiling.encode('corr-1', [download], links)

        read.assert_not_called()
        assert reply['messages'][0]['content']['url'].startswith('http://core/media/')

    @pytest.mark.anyio
    async def test_sends_it_as_the_video_buffer_the_gateway_fetches(self, links, download):
        reply, _ = await ReplyCeiling.encode('corr-1', [download], links)

        content = reply['messages'][0]['content']
        assert (content['type'], content['caption'], 'buffer_b64' in content) == (
            'video_buffer',
            'Gato',
            False,
        )

    @pytest.mark.anyio
    async def test_links_one_file_once_for_the_chat_and_the_status(self, links, download):
        status = replace(download, content=replace(download.content), group_status=True)

        reply, _ = await ReplyCeiling.encode('corr-1', [download, status], links)

        chat_url, status_url = (message['content']['url'] for message in reply['messages'])
        assert chat_url == status_url
