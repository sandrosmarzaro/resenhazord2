from datetime import date

import pytest

from bot.domain.commands.group.birthday import BirthdayCommand
from bot.domain.exceptions import GatewayTimeoutError
from bot.domain.models.chats.birthday import Birthday
from bot.infrastructure.mongo.birthday_store import BirthdayBook, BirthdayCalendar
from tests.factories.command_data import GroupCommandDataFactory, PrivateCommandDataFactory

SENDER = '5511999990000@s.whatsapp.net'
ALICE = '5511999990001@s.whatsapp.net'
BOB = '123456789012345@lid'
BOT = '5511999990009@s.whatsapp.net'


@pytest.fixture
def book(mocker):
    return mocker.AsyncMock(spec=BirthdayBook)


@pytest.fixture
def birthday_calendar(mocker):
    return mocker.AsyncMock(spec=BirthdayCalendar)


@pytest.fixture
def command(book, birthday_calendar, mock_whatsapp):
    mock_whatsapp.lookups.group_metadata.return_value = {'participants': []}
    command = BirthdayCommand(book, birthday_calendar, BOT, today=lambda: date(2026, 10, 23))
    command._whatsapp = mock_whatsapp
    return command


def _group(text: str, **kwargs):
    return GroupCommandDataFactory.build(text=text, sender_jid=SENDER, **kwargs)


class TestMatches:
    @pytest.mark.parametrize(
        'text', [',niver', ',aniversario', ',aniversário', ',birthday', ', NIVER 21/02']
    )
    def test_matches_every_alias(self, command, text):
        assert command.parser.matches(text) is True

    def test_ignores_text_without_the_prefix(self, command):
        assert command.parser.matches('niver') is False


class TestGroupOnly:
    @pytest.mark.anyio
    async def test_rejects_private_chat(self, command):
        messages = await command.run(PrivateCommandDataFactory.build(text=',niver 21/02'))

        assert 'só funciona em grupo' in messages[0].content.text


class TestRegisterSelf:
    @pytest.mark.anyio
    async def test_registers_the_sender(self, command, book):
        data = _group(',niver 21/02')

        await command.run(data)

        book.register.assert_awaited_once_with(data.jid, [Birthday(SENDER, day=21, month=2)])

    @pytest.mark.anyio
    async def test_rejects_an_impossible_date(self, command, book):
        messages = await command.run(_group(',niver 31/02'))

        book.register.assert_not_awaited()
        assert '31/02' in messages[0].content.text

    @pytest.mark.anyio
    async def test_rejects_text_that_is_not_a_date(self, command, book):
        messages = await command.run(_group(',niver amanhã'))

        book.register.assert_not_awaited()
        assert ',niver 21/02' in messages[0].content.text


class TestRegisterMentioned:
    @pytest.mark.anyio
    async def test_pairs_each_mention_with_its_date(self, command, book):
        data = _group(
            ',niver @5511999990001 01/12 @123456789012345 1/11', mentioned_jids=[ALICE, BOB]
        )

        messages = await command.run(data)

        book.register.assert_awaited_once_with(
            data.jid, [Birthday(ALICE, day=1, month=12), Birthday(BOB, day=1, month=11)]
        )
        assert messages[0].content.mentions == [ALICE, BOB]

    @pytest.mark.anyio
    async def test_registers_today_for_a_mention_without_a_date(self, command, book):
        data = _group(',niver @5511999990001', mentioned_jids=[ALICE])

        messages = await command.run(data)

        book.register.assert_awaited_once_with(data.jid, [Birthday(ALICE, day=23, month=10)])
        assert '23/10' in messages[0].content.text

    @pytest.mark.anyio
    async def test_registers_today_only_for_the_mention_without_a_date(self, command, book):
        data = _group(',niver @5511999990001 01/12 @123456789012345', mentioned_jids=[ALICE, BOB])

        await command.run(data)

        book.register.assert_awaited_once_with(
            data.jid, [Birthday(ALICE, day=1, month=12), Birthday(BOB, day=23, month=10)]
        )

    @pytest.mark.anyio
    async def test_rejects_text_after_a_mention_that_is_not_a_date(self, command, book):
        data = _group(',niver @5511999990001 amanhã', mentioned_jids=[ALICE])

        messages = await command.run(data)

        book.register.assert_not_awaited()
        assert '@fulano 01/12' in messages[0].content.text

    @pytest.mark.anyio
    async def test_rejects_an_impossible_date_for_a_mention(self, command, book):
        data = _group(',niver @5511999990001 32/12', mentioned_jids=[ALICE])

        messages = await command.run(data)

        book.register.assert_not_awaited()
        assert '32/12' in messages[0].content.text

    @pytest.mark.anyio
    @pytest.mark.parametrize('date_text', ['01/123', '1/2/1990'])
    async def test_rejects_a_mention_date_with_trailing_digits(self, command, book, date_text):
        data = _group(f',niver @5511999990001 {date_text}', mentioned_jids=[ALICE])

        messages = await command.run(data)

        book.register.assert_not_awaited()
        assert '@fulano 01/12' in messages[0].content.text

    @pytest.mark.anyio
    @pytest.mark.parametrize(
        'text',
        [
            ',niver @5511999990001 01/12 @5511999990001 1/2/1990',
            ',niver @5511999990001 1/2/1990 @5511999990001 01/12',
        ],
    )
    async def test_rejects_a_malformed_date_for_a_repeated_mention(self, command, book, text):
        messages = await command.run(_group(text, mentioned_jids=[ALICE]))

        book.register.assert_not_awaited()
        assert '@fulano 01/12' in messages[0].content.text


class TestList:
    @pytest.mark.anyio
    async def test_lists_from_the_next_birthday_on(self, command, birthday_calendar):
        birthday_calendar.of_chat.return_value = [
            Birthday(ALICE, day=1, month=1),
            Birthday(BOB, day=1, month=12),
            Birthday(SENDER, day=23, month=10),
        ]

        messages = await command.run(_group(',niver'))

        text = messages[0].content.text
        assert text.index('23/10') < text.index('01/12') < text.index('01/01')
        assert messages[0].content.mentions == [SENDER, BOB, ALICE]

    @pytest.mark.anyio
    async def test_says_when_nobody_registered(self, command, birthday_calendar):
        birthday_calendar.of_chat.return_value = []

        messages = await command.run(_group(',niver'))

        assert 'Ninguém' in messages[0].content.text


class TestNames:
    @staticmethod
    async def _listed(command, birthday_calendar, mock_whatsapp, *people: dict):
        birthday_calendar.of_chat.return_value = [
            Birthday(SENDER, day=1, month=1),
            Birthday(ALICE, day=2, month=1),
        ]
        mock_whatsapp.lookups.group_metadata.return_value = {'participants': list(people)}
        [message] = await command.run(_group(',niver'))
        return message.content

    @pytest.mark.anyio
    async def test_only_who_has_no_known_name_is_mentioned(
        self, command, birthday_calendar, mock_whatsapp
    ):
        content = await self._listed(
            command,
            birthday_calendar,
            mock_whatsapp,
            {'id': '7@lid', 'phoneNumber': SENDER, 'notify': 'Sandro'},
            {'id': ALICE},
        )

        assert '- 01/01 Sandro\n- 02/01 @5511999990001\n' in content.text
        assert content.mentions == [ALICE]

    @pytest.mark.anyio
    async def test_the_missing_come_by_name_then_by_number(
        self, command, birthday_calendar, mock_whatsapp
    ):
        content = await self._listed(
            command,
            birthday_calendar,
            mock_whatsapp,
            {'id': '5511999990008@s.whatsapp.net'},
            {'id': '7@lid', 'notify': 'bia'},
            {'id': '8@lid', 'notify': 'Ana'},
            {'id': '9@lid'},
        )

        assert content.text.endswith(
            '🤷 *SEM DATA* 🤷\n\n- Ana\n- bia\n- +5511999990008\n- e mais 1'
        )


class TestWhoIsMissing:
    @staticmethod
    async def _listed(command, birthday_calendar, *known: str):
        birthday_calendar.of_chat.return_value = [Birthday(jid, day=1, month=1) for jid in known]
        [message] = await command.run(_group(',niver'))
        return message.content

    @pytest.mark.anyio
    async def test_shows_the_number_and_mentions_only_who_has_a_date(
        self, command, birthday_calendar, mock_whatsapp
    ):
        mock_whatsapp.lookups.group_metadata.return_value = {
            'participants': [
                {'id': SENDER, 'lid': '1@lid'},
                {'id': ALICE, 'lid': '2@lid'},
                {'id': BOT, 'lid': '3@lid'},
            ]
        }

        content = await self._listed(command, birthday_calendar, SENDER)

        assert content.text.endswith('🤷 *SEM DATA* 🤷\n\n- +5511999990001')
        assert content.mentions == [SENDER]

    @pytest.mark.anyio
    @pytest.mark.parametrize('registered', [BOB, ALICE])
    async def test_a_date_kept_under_either_id_counts(
        self, command, birthday_calendar, mock_whatsapp, registered
    ):
        participants = [{'id': BOB, 'phoneNumber': ALICE}]
        mock_whatsapp.lookups.group_metadata.return_value = {'participants': participants}

        content = await self._listed(command, birthday_calendar, registered)

        assert content.text.endswith('Todo mundo do grupo já tem data!')

    @pytest.mark.anyio
    async def test_never_shows_a_number_the_group_hides(
        self, command, birthday_calendar, mock_whatsapp
    ):
        mock_whatsapp.lookups.group_metadata.return_value = {
            'participants': [{'id': BOB, 'phoneNumber': ALICE}]
        }

        content = await self._listed(command, birthday_calendar, SENDER)

        assert content.text.endswith('1 do grupo, com o número escondido')
        assert '5511999990001' not in content.text

    @pytest.mark.anyio
    async def test_a_big_group_ends_in_a_count(self, command, birthday_calendar, mock_whatsapp):
        numbers = [{'id': f'55119{n:08}@s.whatsapp.net'} for n in range(40)]
        mock_whatsapp.lookups.group_metadata.return_value = {'participants': numbers}

        content = await self._listed(command, birthday_calendar, SENDER)

        assert content.text.count('- +') == 30
        assert content.text.endswith('- e mais 10')

    @pytest.mark.anyio
    async def test_the_dates_still_come_without_whatsapp(
        self, command, birthday_calendar, mock_whatsapp
    ):
        mock_whatsapp.lookups.group_metadata.side_effect = GatewayTimeoutError('group_metadata')

        content = await self._listed(command, birthday_calendar, SENDER)

        assert content.text.endswith('- 01/01 @5511999990000')


class TestSave:
    @pytest.mark.anyio
    async def test_saves_the_quoted_text(self, command, book):
        data = _group(',niver save', quoted_text='feliz aniversário cara')

        await command.run(data)

        book.save_message.assert_awaited_once_with(data.jid, 'feliz aniversário cara')

    @pytest.mark.anyio
    async def test_requires_a_quote(self, command, book):
        messages = await command.run(_group(',niver save'))

        book.save_message.assert_not_awaited()
        assert 'Responda' in messages[0].content.text


class TestRemove:
    @pytest.mark.anyio
    async def test_removes_the_sender(self, command, book):
        book.remove.return_value = 1
        data = _group(',niver remove')

        await command.run(data)

        book.remove.assert_awaited_once_with(data.jid, [SENDER])

    @pytest.mark.anyio
    async def test_removes_the_mentioned(self, command, book):
        book.remove.return_value = 2
        data = _group(',niver remove @5511999990001 @123456789012345', mentioned_jids=[ALICE, BOB])

        messages = await command.run(data)

        book.remove.assert_awaited_once_with(data.jid, [ALICE, BOB])
        assert 'removido' in messages[0].content.text

    @pytest.mark.anyio
    async def test_says_when_there_was_nothing_to_remove(self, command, book):
        book.remove.return_value = 0

        messages = await command.run(_group(',niver remove'))

        assert 'Não achei' in messages[0].content.text
