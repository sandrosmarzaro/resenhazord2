from uuid import UUID

import pytest

from bot.application.announcements.announcement_trial import AnnouncementTrial, NotShownError
from bot.domain.models.chats.announcement import Announcement, Attachment
from bot.domain.models.command.config import Platform
from bot.infrastructure.announcements.draft_store import SqlAttachmentStore

ANNOUNCEMENT = Announcement(UUID(int=7), 'Oi', (Platform.WHATSAPP,))


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def photo(mocker):
    return mocker.Mock(Attachment)


@pytest.fixture
def trial(mocker, photo):
    attachments = mocker.create_autospec(SqlAttachmentStore, instance=True)
    attachments.of.return_value = photo
    return AnnouncementTrial(attachments)


class TestSend:
    @pytest.mark.anyio
    async def test_shows_the_person_the_whole_message(self, trial, photo, mocker):
        person = mocker.AsyncMock(return_value='1')
        trial.register(Platform.WHATSAPP, person)

        await trial.send(Platform.WHATSAPP, '55@s.whatsapp.net', ANNOUNCEMENT)

        chat, notice = person.await_args.args
        assert (chat, notice.text, notice.attachment) == ('55@s.whatsapp.net', 'Oi', photo)

    @pytest.mark.anyio
    @pytest.mark.parametrize('platform', [Platform.WHATSAPP, Platform.DISCORD])
    async def test_tells_when_it_was_not_sent(self, trial, mocker, platform):
        trial.register(Platform.WHATSAPP, mocker.AsyncMock(side_effect=OSError))

        with pytest.raises(NotShownError):
            await trial.send(platform, '55', ANNOUNCEMENT)
