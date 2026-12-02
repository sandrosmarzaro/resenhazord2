import json

from structlog.testing import capture_logs

from bot.adapters.broker.reply_ceiling import ReplyCeiling
from bot.domain.models.contents.video_content import VideoBufferContent
from bot.domain.models.message import BotMessage

MIB = 1024 * 1024


def _video(size: int, *, group_status: bool = False) -> BotMessage:
    return BotMessage(
        jid='g@g.us',
        content=VideoBufferContent(b'v' * size),
        quoted_message_id='ORIG_1',
        expiration=86_400,
        group_status=group_status,
    )


class TestUnderTheCeiling:
    def test_keeps_the_reply_as_is(self):
        reply, body = ReplyCeiling.encode('corr-1', [_video(MIB)])

        assert reply['messages'][0]['content']['type'] == 'video_buffer'
        assert json.loads(body) == reply


class TestOverTheCeiling:
    def test_answers_with_a_notice_in_place_of_the_media(self):
        reply, _ = ReplyCeiling.encode('corr-1', [_video(18 * MIB)])

        [notice] = reply['messages']
        assert notice['content'] == {'type': 'text', 'text': ReplyCeiling.TOO_LARGE_MESSAGE}
        assert (notice['jid'], notice['quoted_message_id'], notice['expiration']) == (
            'g@g.us',
            'ORIG_1',
            86_400,
        )

    def test_publishes_a_body_the_gateway_accepts(self):
        _, body = ReplyCeiling.encode('corr-1', [_video(18 * MIB)])

        assert len(body) <= ReplyCeiling.MAX_BYTES

    def test_sends_the_notice_to_the_chat_not_the_group_status(self):
        reply, _ = ReplyCeiling.encode('corr-1', [_video(18 * MIB, group_status=True)])

        assert 'group_status' not in reply['messages'][0]

    def test_counts_every_message_of_the_reply(self):
        reply, _ = ReplyCeiling.encode('corr-1', [_video(10 * MIB), _video(10 * MIB)])

        assert [message['content']['type'] for message in reply['messages']] == ['text']

    def test_logs_the_size_it_refused(self):
        with capture_logs() as logs:
            _, body = ReplyCeiling.encode('corr-1', [_video(18 * MIB)])

        [log] = [log for log in logs if log['event'] == 'reply_too_large']
        assert log['limit'] == ReplyCeiling.MAX_BYTES
        assert log['bytes'] > ReplyCeiling.MAX_BYTES
        assert len(body) < log['bytes']
