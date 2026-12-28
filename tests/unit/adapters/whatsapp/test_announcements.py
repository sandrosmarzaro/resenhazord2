import pytest

from bot.adapters.whatsapp.announcements import WhatsAppAnnouncements
from bot.domain.exceptions import GatewayTimeoutError, MediaUnavailableError
from bot.domain.models.chats.announcement import Attachment, Notice
from bot.infrastructure.outside.media_links import MediaLinks

GROUP = '1@g.us'
OI = Notice('Oi', '3EB0A')
OPTIONS = {'messageId': '3EB0A'}
ME = '55@s.whatsapp.net'
LINK = 'http://core/media/1'


def with_file(mimetype, data=b'data'):
    return Notice('Oi', '3EB0A', Attachment.of('arquivo', mimetype, data))


@pytest.fixture
def links(mocker):
    links = mocker.create_autospec(MediaLinks, instance=True)
    links.publish.return_value = LINK
    return links


@pytest.fixture
def clock(mocker):
    return mocker.Mock(return_value=0.0)


@pytest.fixture
def announcements(mock_whatsapp, links, clock):
    return WhatsAppAnnouncements(mock_whatsapp, links, ME, clock)


def sent(whatsapp):
    return [call.args for call in whatsapp.actions.send_message.await_args_list]


class TestSend:
    @pytest.mark.anyio
    async def test_uses_the_id_it_was_given(self, announcements, mock_whatsapp):
        assert await announcements.to_group(GROUP, OI) == '3EB0A'

        assert sent(mock_whatsapp) == [(GROUP, {'text': 'Oi'}, OPTIONS)]

    @pytest.mark.anyio
    async def test_nothing_waits_in_the_queue_while_whatsapp_is_away(
        self, announcements, mock_whatsapp
    ):
        mock_whatsapp.lookups.group_metadata.side_effect = GatewayTimeoutError('group_metadata')

        with pytest.raises(GatewayTimeoutError):
            await announcements.to_group(GROUP, OI)

        mock_whatsapp.actions.send_message.assert_not_awaited()

    @pytest.mark.anyio
    async def test_a_person_is_not_a_group_to_ask_about(self, announcements, mock_whatsapp):
        await announcements.to_person('77@lid', OI)

        assert sent(mock_whatsapp) == [('77@lid', {'text': 'Oi'}, OPTIONS)]
        mock_whatsapp.lookups.group_metadata.assert_not_awaited()

    @pytest.mark.anyio
    @pytest.mark.parametrize('leaving', ['to_person', 'retract'])
    async def test_what_goes_to_a_person_does_not_wait_either(
        self, announcements, mock_whatsapp, leaving
    ):
        mock_whatsapp.lookups.on_whatsapp.side_effect = GatewayTimeoutError('on_whatsapp')

        with pytest.raises(GatewayTimeoutError):
            await getattr(announcements, leaving)('77@lid', OI)

        mock_whatsapp.lookups.on_whatsapp.assert_awaited_once_with([ME])
        mock_whatsapp.actions.send_message.assert_not_awaited()


class TestAttachment:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('mimetype', 'content'),
        [
            ('image/png', {'image': {'url': LINK}}),
            ('video/mp4', {'video': {'url': LINK}}),
            ('application/pdf', {'document': {'url': LINK}, 'fileName': 'arquivo'}),
        ],
    )
    async def test_goes_by_link_with_the_text_under_it(
        self, announcements, mock_whatsapp, mimetype, content
    ):
        await announcements.to_group(GROUP, with_file(mimetype))

        expected = content | {'mimetype': mimetype, 'caption': 'Oi'}
        assert sent(mock_whatsapp) == [(GROUP, expected, OPTIONS)]

    @pytest.mark.anyio
    async def test_the_text_of_an_audio_goes_after_it(self, announcements, mock_whatsapp):
        assert await announcements.to_group(GROUP, with_file('audio/mpeg')) == '3EB0A'

        audio = {'audio': {'url': LINK}, 'mimetype': 'audio/mpeg'}
        assert sent(mock_whatsapp) == [
            (GROUP, audio, OPTIONS),
            (GROUP, {'text': 'Oi'}, {'messageId': '3EB0A00'}),
        ]

    @pytest.mark.anyio
    async def test_one_link_serves_the_next_minutes(self, announcements, links, clock):
        await announcements.to_group(GROUP, with_file('image/png'))
        clock.return_value = WhatsAppAnnouncements.LINK_SECONDS - 1
        await announcements.to_group(GROUP, with_file('image/png'))
        links.publish.assert_awaited_once_with(b'data')

        clock.return_value = WhatsAppAnnouncements.LINK_SECONDS + 1
        await announcements.to_group(GROUP, with_file('image/png'))
        await announcements.to_group(GROUP, with_file('image/png', b'other'))

        assert [call.args[0] for call in links.publish.await_args_list] == [
            b'data',
            b'data',
            b'other',
        ]

    @pytest.mark.anyio
    async def test_needs_links_the_gateway_can_open(self, mock_whatsapp):
        announcements = WhatsAppAnnouncements(mock_whatsapp, None, ME)
        notice = with_file('image/png')

        with pytest.raises(MediaUnavailableError):
            await announcements.to_group(GROUP, notice)

        mock_whatsapp.actions.send_message.assert_not_awaited()


class TestRetract:
    @pytest.mark.anyio
    async def test_deletes_the_message_and_the_text_after_an_audio(
        self, announcements, mock_whatsapp
    ):
        await announcements.retract(GROUP, '3EB0A')

        keys = [content['delete'] for _, content in sent(mock_whatsapp)]
        assert keys == [
            {'remoteJid': GROUP, 'fromMe': True, 'id': '3EB0A'},
            {'remoteJid': GROUP, 'fromMe': True, 'id': '3EB0A00'},
        ]
