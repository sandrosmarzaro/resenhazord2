import pytest

from bot.domain.commands.bot.announcements import AnnouncementsCommand
from bot.domain.models.command.config import Platform
from bot.infrastructure.announcements.subscriber_store import SqlSubscriberStore
from tests.factories.command_data import GroupCommandDataFactory, PrivateCommandDataFactory

NUMBER = '5511999990000@s.whatsapp.net'
LID = '777@lid'


@pytest.fixture
def subscribers(mocker):
    return mocker.create_autospec(SqlSubscriberStore, instance=True)


@pytest.fixture
def command(subscribers, mock_whatsapp):
    command = AnnouncementsCommand(subscribers)
    command._whatsapp = mock_whatsapp
    return command


async def answer(command, data):
    [message] = await command.run(data)
    return message.content.text


def private(text, jid=NUMBER, platform='whatsapp'):
    return PrivateCommandDataFactory.build(text=text, jid=jid, platform=platform)


class TestAbout:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        'data',
        [
            GroupCommandDataFactory.build(text=',avisos'),
            GroupCommandDataFactory.build(text=',avisos on'),
            private(',avisos'),
            private(',avisos talvez'),
        ],
    )
    async def test_says_how_to_turn_them_on_and_off(self, command, subscribers, data):
        text = await answer(command, data)

        assert ',config off avisos' in text
        assert ',avisos on' in text
        subscribers.add.assert_not_awaited()


class TestOn:
    @pytest.mark.anyio
    async def test_keeps_the_person_by_lid(self, command, subscribers, mock_whatsapp):
        mock_whatsapp.lookups.on_whatsapp.return_value = [
            {'jid': NUMBER, 'exists': True, 'lid': LID}
        ]

        assert ',avisos off' in await answer(command, private(',avisos on'))

        subscribers.add.assert_awaited_once_with(Platform.WHATSAPP, LID, NUMBER)

    @pytest.mark.anyio
    @pytest.mark.parametrize('found', [[], [{'jid': NUMBER, 'exists': True, 'lid': None}]])
    async def test_keeps_the_number_when_there_is_no_lid(
        self, command, subscribers, mock_whatsapp, found
    ):
        mock_whatsapp.lookups.on_whatsapp.return_value = found

        await answer(command, private(',avisos ON'))

        subscribers.add.assert_awaited_once_with(Platform.WHATSAPP, NUMBER, NUMBER)

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('sender', 'person'),
        [
            ((LID, 'whatsapp'), LID),
            (('42', 'telegram'), 'telegram:42'),
            (('42', 'discord'), 'discord:42'),
        ],
    )
    async def test_an_id_that_never_changes_is_not_looked_up(
        self, command, subscribers, sender, person
    ):
        await answer(command, private(',avisos on', *sender))

        jid, platform = sender
        subscribers.add.assert_awaited_once_with(Platform(platform), person, jid)
        command.whatsapp.lookups.on_whatsapp.assert_not_awaited()

    @pytest.mark.anyio
    async def test_is_not_offered_without_the_keys(self):
        text = await answer(AnnouncementsCommand(), private(',avisos on'))

        assert 'Ainda não consigo' in text


class TestOff:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ('was_there', 'words'), [(True, 'apaguei seu contato'), (False, 'não estava na lista')]
    )
    async def test_forgets_the_person_by_either_id(
        self, command, subscribers, mock_whatsapp, was_there, words
    ):
        mock_whatsapp.lookups.on_whatsapp.return_value = [
            {'jid': NUMBER, 'exists': True, 'lid': LID}
        ]
        subscribers.remove.return_value = was_there

        assert words in await answer(command, private(',avisos off'))

        subscribers.remove.assert_awaited_once_with(Platform.WHATSAPP, [NUMBER, LID])
